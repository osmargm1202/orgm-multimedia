import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from orgm_home.agent import Controller
from orgm_home.config import App
from orgm_home.protocol import AgentClient, ControlError


def run(awaitable):
    return asyncio.run(awaitable)


@pytest.fixture
def controller(configured, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    result = Controller(configured[0])
    result.sway = AsyncMock(return_value=[])
    result.mute_application = AsyncMock(return_value=True)
    result.native_key = AsyncMock()
    return result


def window(app="youtube", con_id=42):
    return {
        "type": "con",
        "id": con_id,
        "pid": 99999,
        "app_id": "rocks.shy.VacuumTube" if app == "youtube" else f"orgm-home-{app}",
        "name": app,
        "marks": [],
        "focused": True,
    }


def test_existing_windows_reused_after_agent_restart(controller):
    target = {**window(), "focused": False}
    controller.tree = AsyncMock(return_value={"nodes": [target]})
    controller.spawn = AsyncMock()
    result = run(controller.dispatch({"action": "activate", "id": "youtube"}))
    assert result["app"] == "youtube"
    controller.spawn.assert_not_called()
    calls = [str(call.args[0]) for call in controller.sway.call_args_list]
    assert "[con_id=42] focus" in calls
    assert "[con_id=42] move container to workspace number 2" in calls
    assert all("kill" not in call for call in calls)


def test_mark_identification_survives_title_class_changes(controller):
    item = window()
    item["app_id"] = "changed"
    item["name"] = "Untrusted ; exec reboot"
    item["marks"] = ["orgm-home-youtube"]
    assert controller.identify(item).id == "youtube"


def test_home_preserves_other_windows(controller):
    controller.tree = AsyncMock(return_value={"nodes": [window("home"), window()]})
    controller.active = "youtube"
    run(controller.dispatch({"action": "home"}))
    assert all("kill" not in call.args[0] for call in controller.sway.call_args_list)
    controller.mute_application.assert_any_await(controller.apps["youtube"], True)
    controller.native_key.assert_awaited_once_with(102)


@pytest.mark.parametrize('target',['home','spotify','youtube'])
def test_pressure_never_closes_home_music_or_the_current_source(controller,monkeypatch,target):
    controller.tree=AsyncMock(return_value={'nodes':[window('youtube')]})
    killer=AsyncMock()
    monkeypatch.setattr('orgm_home.agent.asyncio.to_thread',killer)
    assert not run(controller.relieve_pressure(target))
    killer.assert_not_called()


def test_pressure_closes_only_the_requested_background_family(controller,monkeypatch):
    background=window('browser',7);background['focused']=False;background['pid']=321
    controller.tree=AsyncMock(return_value={'nodes':[window('youtube'),background]})
    killer=AsyncMock(return_value=True)
    monkeypatch.setattr('orgm_home.agent.asyncio.to_thread',killer)
    assert run(controller.relieve_pressure('browser'))
    assert killer.call_args.args[1]=={321}
    controller.sway.assert_not_called()
    assert controller.resources.notice['app']=='browser'


def test_sustained_pressure_terminates_a_real_background_process_only(controller):
    import subprocess
    import sys
    foreground=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'])
    background=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'])
    try:
        active=window('youtube');active['pid']=foreground.pid
        hidden=window('browser',7);hidden['pid']=background.pid;hidden['focused']=False
        controller.tree=AsyncMock(return_value={'nodes':[active,hidden]})
        guard=controller.resources
        assert guard.observe(95,'youtube',['youtube','browser'],{'browser'},now=0) is None
        target=guard.observe(95,'youtube',['youtube','browser'],{'browser'},now=60)
        assert target=='browser' and run(controller.relieve_pressure(target))
        assert background.wait(timeout=3)<0
        assert foreground.poll() is None
        assert controller.resources.notice['app']=='browser'
    finally:
        for process in [foreground,background]:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=3)


@pytest.mark.parametrize('key,code,modifiers', [('up',103,0),('down',108,0),('left',105,0),('right',106,0),('ok',28,0),('back',1,0),('tab',15,0),('shift-tab',15,1)])
def test_home_accepts_remote_navigation(controller, monkeypatch, key, code, modifiers):
    monkeypatch.setattr('orgm_home.agent.command',AsyncMock(return_value=''))
    controller.tree=AsyncMock(return_value={'nodes':[window('home')]})
    assert run(controller.status())['capabilities']['keys']
    run(controller.dispatch({'action':'key','key':key}))
    if modifiers:
        controller.native_key.assert_awaited_once_with(code,modifiers=modifiers)
    else:
        controller.native_key.assert_awaited_once_with(code)


@pytest.mark.parametrize('key',['play','stop','next','previous','backspace','space'])
def test_home_rejects_media_transport_and_editing(controller, monkeypatch, key):
    monkeypatch.setattr('orgm_home.agent.command',AsyncMock(return_value=''))
    controller.tree=AsyncMock(return_value={'nodes':[window('home')]})
    with pytest.raises(ControlError):
        run(controller.dispatch({'action':'key','key':key}))
    controller.native_key.assert_not_called()


def test_switch_reuses_open_source_without_visiting_home(controller):
    controller.tree = AsyncMock(return_value={"nodes": [{**window("browser", 7), "focused": False}, window()]})
    controller.spawn = AsyncMock()
    controller.active = "youtube"
    result = run(controller.dispatch({"action": "switch-app", "id": "browser"}))
    assert result["app"] == "browser"
    controller.spawn.assert_not_called()
    calls = [call.args[0] for call in controller.sway.call_args_list]
    assert "[con_id=7] focus" in calls
    assert not any("workspace number 1" == call or "kill" in call for call in calls)
    controller.mute_application.assert_any_await(controller.apps["youtube"], True)


@pytest.mark.parametrize("app_id,status", [("youtube", 409), ("arbitrary", 404)])
def test_switch_never_launches_a_closed_or_unknown_source(controller, app_id, status):
    controller.tree = AsyncMock(return_value={"nodes": [window("home")]})
    controller.spawn = AsyncMock()
    with pytest.raises(ControlError) as error:
        run(controller.dispatch({"action": "switch-app", "id": app_id}))
    assert error.value.status == status
    controller.spawn.assert_not_called()
    controller.sway.assert_not_called()


def test_previous_web_element_uses_shift_tab(controller, monkeypatch):
    monkeypatch.setattr("orgm_home.agent.command", AsyncMock(return_value=""))
    controller.tree = AsyncMock(return_value={"nodes": [window("browser")]})
    run(controller.dispatch({"action": "key", "key": "shift-tab"}))
    controller.native_key.assert_awaited_once_with(15, modifiers=1)


@pytest.mark.parametrize("separator", [b"\0", b" "])
def test_chrome_app_mode_recovered_from_own_profile(controller, monkeypatch, separator):
    controller.apps["netflix"] = App(
        id="netflix",
        name="Netflix",
        type="chrome",
        workspace="4",
        match="orgm-home-netflix",
        url="https://www.netflix.com",
    )
    item = window("netflix")
    item["app_id"] = "chrome-www.netflix.com__-Default"
    item["name"] = "A redirected login page"
    profile = Path.home() / ".local/share/orgm-home/chrome/netflix"
    monkeypatch.setattr(
        Path,
        "read_bytes",
        lambda self: (
            separator.join([b"chrome", str(f"--user-data-dir={profile}").encode()])
            + b"\0"
        ),
    )
    assert controller.identify(item).id == "netflix"
    monkeypatch.setattr(
        Path, "read_bytes", lambda self: b"chrome\0--user-data-dir=/unmanaged\0"
    )
    assert controller.identify(item) is None


def test_concurrent_activation_only_launches_once(controller):
    item = None

    async def find(app):
        return item

    async def spawn(args):
        nonlocal item
        await asyncio.sleep(0.01)
        item = window()
        return AsyncMock(returncode=None)

    controller.find = find
    controller.spawn = AsyncMock(side_effect=spawn)

    async def check():
        await asyncio.gather(
            *(
                controller.dispatch({"action": "activate", "id": "youtube"})
                for _ in range(3)
            )
        )

    run(check())
    controller.spawn.assert_awaited_once_with(
        ["flatpak", "run", "rocks.shy.VacuumTube"]
    )


def test_unknown_action_and_id_do_not_invoke_tools(controller):
    controller.spawn = AsyncMock()
    for request in [
        {"action": "shell", "command": "id"},
        {"action": "activate", "id": "x;reboot"},
    ]:
        with pytest.raises(ControlError):
            run(controller.dispatch(request))
    controller.spawn.assert_not_called()
    controller.sway.assert_not_called()


def test_agent_text_passes_verbatim_to_clipboard_stdin(controller, monkeypatch):
    controller.status = AsyncMock(return_value={"capabilities": {"text": True}})
    command = AsyncMock(return_value="")
    monkeypatch.setattr("orgm_home.agent.command", command)
    run(controller.dispatch({"action": "text", "text": "--help; $(id)"}))
    command.assert_any_await(
        "wl-copy", "--type", "text/plain", input_text="--help; $(id)", capture=False
    )


def test_private_files_and_path_traversal_rejected(controller, tmp_path):
    root = tmp_path / "Videos"
    root.mkdir()
    (root / "movie.mp4").write_bytes(b"")
    (root / "private.txt").write_text("private")
    (root / "link.mp4").symlink_to(root / "private.txt")
    assert run(controller.dispatch({"action": "local-files"})) == {
        "files": ["movie.mp4"]
    }
    for name in ["../private.mp4", "link.mp4", "private.txt"]:
        with pytest.raises(ControlError):
            run(controller.dispatch({"action": "play-file", "name": name}))


def test_new_browser_url_reuses_window(controller, monkeypatch):
    controller.tree = AsyncMock(return_value={"nodes": [window("browser")]})
    controller.spawn = AsyncMock()
    command = AsyncMock(return_value="")
    monkeypatch.setattr("orgm_home.agent.command", command)
    navigate=AsyncMock()
    monkeypatch.setattr("orgm_home.agent.BrowserControl.navigate",navigate)
    run(controller.activate("browser", "https://example.com/"))
    controller.spawn.assert_not_awaited()
    navigate.assert_awaited_once_with("https://example.com/")


def test_agent_client_timeout_and_response(tmp_path):
    path = tmp_path / "agent.sock"

    async def check():
        async def handler(reader, writer):
            req = json.loads(await reader.readline())
            writer.write(
                json.dumps({"ok": True, "data": {"action": req["action"]}}).encode()
                + b"\n"
            )
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        server = await asyncio.start_unix_server(handler, str(path))
        async with server:
            assert await AgentClient(path).call("status") == {"action": "status"}
        with pytest.raises(ControlError):
            await AgentClient(tmp_path / "missing").call("status")

    run(check())


def test_transport_controls_are_scoped_to_current_mpris_player(controller, monkeypatch):
    controller.apps["spotify"] = App(
        "spotify",
        "flatpak",
        "Spotify",
        "3",
        appId="com.spotify.Client",
        player="spotify",
    )
    controller.status = AsyncMock(
        return_value={"app": "spotify", "capabilities": {"stop": True, "next": True}}
    )
    command = AsyncMock(return_value="")
    monkeypatch.setattr("orgm_home.agent.command", command)
    for key in ("stop", "next", "previous"):
        run(controller.dispatch({"action": "key", "key": key}))
        command.assert_any_await("playerctl", "--player=spotify", key)


def test_unavailable_transport_controls_are_rejected(controller, monkeypatch):
    controller.status = AsyncMock(
        return_value={"app": "browser", "capabilities": {"stop": False, "next": False}}
    )
    command = AsyncMock()
    monkeypatch.setattr("orgm_home.agent.command", command)
    with pytest.raises(ControlError):
        run(controller.dispatch({"action": "key", "key": "next"}))
    command.assert_not_called()


def test_brightness_controls_only_fixed_internal_backlight(controller, monkeypatch):
    command = AsyncMock(return_value="")
    monkeypatch.setattr("orgm_home.agent.command", command)
    run(controller.dispatch({"action": "brightness", "value": 35}))
    command.assert_awaited_once_with(
        "brightnessctl", "--device=intel_backlight", "set", "35%"
    )
    for value in [0, True, "35", 101]:
        with pytest.raises(ControlError):
            run(controller.dispatch({"action": "brightness", "value": value}))


def test_rotation_toggles_only_internal_output_and_preserves_choice(
    controller, monkeypatch
):
    command = AsyncMock(
        return_value=json.dumps(
            [
                {"name": "eDP-1", "transform": "normal"},
                {"name": "HDMI-A-1", "transform": "normal"},
            ]
        )
    )
    monkeypatch.setattr("orgm_home.agent.command", command)
    assert run(controller.dispatch({"action": "rotate"})) == {"rotation": "180"}
    controller.sway.assert_any_await("output eDP-1 transform 180")
    controller.sway.assert_any_await("input type:touch map_to_output eDP-1")
    assert (controller.state_dir / "rotation").read_text() == "180"
    assert not any("HDMI" in call.args[0] for call in controller.sway.call_args_list)
    command.return_value = json.dumps([{"name": "eDP-1", "transform": "180"}])
    assert run(controller.dispatch({"action": "rotate"})) == {"rotation": "normal"}


def test_late_audio_recovers_active_chrome_and_silences_hidden_app(
    controller, monkeypatch
):
    controller.apps["netflix"] = App(
        id="netflix",
        name="Netflix",
        type="chrome",
        workspace="4",
        match="orgm-home-netflix",
    )
    netflix, youtube = window("netflix", 7), window("youtube", 8)
    netflix["pid"], youtube["pid"] = 100, 200
    youtube["focused"] = False
    controller.tree = AsyncMock(return_value={"nodes": [netflix, youtube]})
    monkeypatch.setattr(controller, "ancestors", lambda pid: {str(pid)})
    streams = [
        {"index": 1, "mute": True, "properties": {"application.process.id": "100"}},
        {"index": 2, "mute": False, "properties": {"application.process.id": "200"}},
    ]
    command = AsyncMock(return_value=json.dumps(streams))
    monkeypatch.setattr("orgm_home.agent.command", command)
    run(controller.reconcile_audio())
    command.assert_any_await("pactl", "set-sink-input-mute", "1", "0")
    command.assert_any_await("pactl", "set-sink-input-mute", "2", "1")
    assert not any(call.args[0] == "wpctl" for call in command.call_args_list)
    netflix["focused"], youtube["focused"] = False, True
    streams[0]["mute"], streams[1]["mute"] = False, True
    command.return_value = json.dumps(streams)
    command.reset_mock()
    run(controller.reconcile_audio())
    command.assert_any_await("pactl", "set-sink-input-mute", "2", "0")
    assert controller.active == "youtube"


def test_background_preference_is_validated_and_persisted(controller):
    assert run(controller.dispatch({"action": "preferences"}))["background"] == "costa"
    assert run(controller.dispatch({"action": "background", "id": "bosque"})) == {
        "background": "bosque"
    }
    assert run(controller.dispatch({"action": "preferences"}))["background"] == "bosque"
    for value in ["../../etc/passwd", "https://evil.example/a.png", None]:
        with pytest.raises(ControlError):
            run(controller.dispatch({"action": "background", "id": value}))


def test_web_back_uses_real_alt_left_keycode(controller, monkeypatch):
    controller.status = AsyncMock(
        return_value={"app": "browser", "capabilities": {"keys": True}}
    )
    controller.native_key = AsyncMock()
    run(controller.dispatch({"action": "key", "key": "back"}))
    controller.native_key.assert_awaited_once_with(105, modifiers=8)


@pytest.mark.parametrize("marked_popup", [False, True])
def test_activation_prefers_original_window_over_popup(controller, marked_popup):
    original, popup = window("browser", 50), window("browser", 51)
    original["marks"] = ["orgm-home-browser"]
    if marked_popup:
        popup["marks"] = ["orgm-home-browser"]
    controller.tree = AsyncMock(return_value={"nodes": [popup, original]})
    assert run(controller.find(controller.apps["browser"]))["id"] == 50


def test_close_targets_focused_popup_and_returns_to_original(controller):
    original, popup = window("browser", 50), window("browser", 51)
    original["focused"] = False
    original["marks"] = ["orgm-home-browser"]
    controller.tree = AsyncMock(side_effect=[
        {"nodes": [popup, original]},
        {"nodes": [original]},
        {"nodes": [original]},
    ])
    controller.activate = AsyncMock(return_value={"app": "browser"})
    assert run(controller.dispatch({"action": "close"})) == {"app": "browser"}
    controller.sway.assert_awaited_once_with("[con_id=51] kill")
    controller.activate.assert_awaited_once_with("browser")


def test_close_last_window_returns_home_without_relaunching(controller):
    controller.tree = AsyncMock(side_effect=[
        {"nodes": [window("youtube", 50)]}, {"nodes": []}, {"nodes": []}
    ])
    controller.activate = AsyncMock(return_value={"app": "home"})
    run(controller.dispatch({"action": "close"}))
    controller.sway.assert_awaited_once_with("[con_id=50] kill")
    controller.activate.assert_awaited_once_with("home")


def test_close_app_closes_all_its_windows_without_changing_home_focus(controller):
    home, original, popup = window("home", 1), window("browser", 50), window("browser", 51)
    original["focused"] = popup["focused"] = False
    controller.tree = AsyncMock(side_effect=[{"nodes": [home, original, popup]}, {"nodes": [home]}])
    controller.activate = AsyncMock()
    assert run(controller.dispatch({"action": "close-app", "id": "browser"})) == {"closed": "browser"}
    assert {call.args[0] for call in controller.sway.call_args_list} == {"[con_id=50] kill", "[con_id=51] kill"}
    controller.activate.assert_not_called()


def test_close_app_focused_returns_home_and_preserves_other_sources(controller, monkeypatch):
    command = AsyncMock(return_value="")
    monkeypatch.setattr("orgm_home.agent.command", command)
    youtube, browser = window("youtube", 50), window("browser", 51)
    browser["focused"] = False
    controller.tree = AsyncMock(side_effect=[{"nodes": [youtube, browser]}, {"nodes": [browser]}])
    controller.activate = AsyncMock(return_value={"app": "home"})
    assert run(controller.dispatch({"action": "close-app", "id": "youtube"})) == {"app": "home"}
    controller.sway.assert_awaited_once_with("[con_id=50] kill")
    controller.activate.assert_awaited_once_with("home")
    command.assert_awaited_once_with("flatpak", "kill", "rocks.shy.VacuumTube", check=False)


@pytest.mark.parametrize("app", ["home", "unknown"])
def test_close_app_protects_home_and_unknown_apps(controller, app):
    with pytest.raises(ControlError):
        run(controller.dispatch({"action": "close-app", "id": app}))
    controller.sway.assert_not_called()


def test_close_already_closed_app_is_idempotent(controller, monkeypatch):
    monkeypatch.setattr("orgm_home.agent.command", AsyncMock(return_value=""))
    controller.tree = AsyncMock(return_value={"nodes": [window("home")]})
    controller.activate = AsyncMock()
    assert run(controller.dispatch({"action": "close-app", "id": "youtube"})) == {"closed": "youtube"}
    controller.sway.assert_not_called()
    controller.activate.assert_not_called()


def test_close_airplay_does_not_kill_the_video_window_already_removed_by_systemd(controller, monkeypatch):
    controller.apps['airplay']=App('airplay','airplay','AirPlay','14',match='uxplay|orgm-home-airplay')
    home, waiting, stream = window('home',1), window('airplay',100), window('airplay',101)
    waiting['focused']=stream['focused']=False;stream['app_id']='uxplay'
    controller.tree=AsyncMock(side_effect=[{'nodes':[home,waiting,stream]},{'nodes':[home,waiting]},{'nodes':[home]}])
    controller.activate=AsyncMock()
    command=AsyncMock(return_value='');monkeypatch.setattr('orgm_home.agent.command',command)
    assert run(controller.dispatch({'action':'close-app','id':'airplay'}))=={'closed':'airplay'}
    command.assert_awaited_once_with('systemctl','--user','stop','orgm-home-airplay.service')
    controller.sway.assert_awaited_once_with('[con_id=100] kill')
    controller.activate.assert_not_called()


def test_max_link_reuses_its_saved_profile_without_opening_browser(controller, monkeypatch):
    controller.apps["max"] = App("max", "chrome", "Max", "5", url="https://play.max.com", match="orgm-home-max")
    url = "https://play.max.com/video/fixture"
    monkeypatch.setattr("orgm_home.agent.validate_max_url", AsyncMock(return_value=url))
    navigate=AsyncMock()
    monkeypatch.setattr("orgm_home.agent.BrowserControl.navigate",navigate)
    controller.tree = AsyncMock(return_value={"nodes": [window("max")]})
    controller.spawn = AsyncMock()
    assert run(controller.dispatch({"action": "open-max", "url": url}))["app"] == "max"
    controller.spawn.assert_not_awaited()
    navigate.assert_awaited_once_with(url)


@pytest.mark.parametrize("focused", [window("home"), {**window(), "app_id": "unmanaged"}])
def test_close_never_targets_home_or_an_unmanaged_window(controller, focused):
    controller.tree = AsyncMock(return_value={"nodes": [focused]})
    with pytest.raises(ControlError):
        run(controller.dispatch({"action": "close"}))
    controller.sway.assert_not_called()


def test_chrome_popup_with_generic_app_id_belongs_to_its_profile(controller, monkeypatch):
    popup = window("browser")
    popup["app_id"] = "google-chrome"
    profile = Path.home() / ".local/share/orgm-home/chrome/browser"
    monkeypatch.setattr(Path, "read_bytes", lambda self: f"chrome\0--user-data-dir={profile}\0".encode())
    assert controller.identify(popup).id == "browser"


def test_new_chrome_popup_closes_and_returns_to_original(controller):
    original, popup = window("browser", 50), window("browser", 51)
    original["focused"] = False
    controller.known_windows = {50}
    controller.tree = AsyncMock(return_value={"nodes": [original, popup]})
    run(controller.reconcile_windows())
    assert [call.args[0] for call in controller.sway.call_args_list] == [
        "[con_id=51] kill", "[con_id=50] focus"]


def test_background_popup_closes_without_switching_apps(controller):
    active, original, popup = window("home", 1), window("browser", 50), window("browser", 51)
    original["focused"] = popup["focused"] = False
    controller.tree = AsyncMock(return_value={"nodes": [active, original, popup]})
    run(controller.reconcile_windows())
    controller.sway.assert_awaited_once_with("[con_id=51] kill")


def test_restarting_agent_preserves_marked_main_even_if_newer(controller):
    original, popup = window("browser", 60), window("browser", 51)
    original["marks"] = ["orgm-home-browser"]
    original["focused"] = popup["focused"] = False
    controller.tree = AsyncMock(return_value={"nodes": [popup, original]})
    run(controller.reconcile_windows())
    controller.sway.assert_awaited_once_with("[con_id=51] kill")


def test_guard_leaves_single_app_windows_and_unmanaged_windows_alone(controller):
    controller.tree = AsyncMock(return_value={"nodes": [window('home', 1), window('browser', 2), window('netflix', 3), window('unknown', 4)]})
    run(controller.reconcile_windows())
    controller.sway.assert_not_called()



def spotify_app(controller):
    controller.apps['spotify'] = App('spotify', 'flatpak', 'Spotify', '3', appId='com.spotify.Client', player='spotify', match='spotify')
    return controller.apps['spotify']


def test_leaving_spotify_does_not_pause_or_mute_it(controller, monkeypatch):
    spotify_app(controller)
    controller.active = 'spotify'
    command = AsyncMock(return_value='')
    monkeypatch.setattr('orgm_home.agent.command', command)
    run(controller.pause_previous(controller.apps['home']))
    command.assert_not_called()
    controller.mute_application.assert_not_called()


@pytest.mark.parametrize('foreground,has_sound', [('home', False), ('browser', False), ('browser', True)])
def test_spotify_yields_only_when_selected_app_has_a_running_audio_stream(controller, monkeypatch, foreground, has_sound):
    spotify_app(controller)
    view = window(foreground, 80)
    controller.tree = AsyncMock(return_value={'nodes':[view]})
    music={'index':1,'mute':False,'corked':False,'properties':{'application.name':'Spotify'}}
    other={'index':2,'mute':True,'corked':not has_sound,'properties':{}}
    controller.stream_app = lambda stream, views: controller.apps['spotify' if stream['index']==1 else foreground]
    command=AsyncMock(return_value=json.dumps([music,other]))
    monkeypatch.setattr('orgm_home.agent.command',command)
    run(controller.reconcile_audio())
    if has_sound:
        command.assert_any_await('playerctl','--player=spotify','pause',check=False)
        command.assert_any_await('pactl','set-sink-input-mute','1','1')
        assert controller.audio_app == foreground
        command.reset_mock()
        run(controller.reconcile_audio())
        assert not any(c.args[0]=='playerctl' for c in command.call_args_list)
    else:
        assert not any(c.args[0]=='playerctl' for c in command.call_args_list)
        assert not any(c.args==('pactl','set-sink-input-mute','1','1') for c in command.call_args_list)
        assert controller.audio_app == 'spotify'
    assert not any(c.args[0]=='wpctl' for c in command.call_args_list)


def test_airplay_starts_receiver_and_prefers_stream_over_waiting_page(controller, monkeypatch):
    controller.apps['airplay']=App('airplay','airplay','AirPlay','14',url='http://127.0.0.1:8765/airplay',match='uxplay|orgm-home-airplay',control='receiver')
    waiting,stream=window('airplay',100),window('airplay',101)
    waiting['marks']=['orgm-home-airplay']
    stream['app_id']='uxplay'
    controller.tree=AsyncMock(return_value={'nodes':[waiting,stream]})
    command=AsyncMock(return_value='')
    monkeypatch.setattr('orgm_home.agent.command',command)
    assert run(controller.find(controller.apps['airplay']))['id']==101
    run(controller.activate('airplay'))
    command.assert_any_await('systemctl','--user','start','orgm-home-airplay.service')
    controller.sway.assert_any_await('[con_id=101] focus')


def test_incoming_native_airplay_video_selects_receiver_from_home(controller):
    controller.apps['airplay']=App('airplay','airplay','AirPlay','14',match='uxplay|orgm-home-airplay')
    home, stream = window('home',1), window('airplay',101)
    stream['app_id']='uxplay'; stream['focused']=False
    controller.known_windows={1}
    controller.tree=AsyncMock(return_value={'nodes':[home,stream]})
    controller.activate=AsyncMock()
    run(controller.reconcile_windows())
    controller.activate.assert_awaited_once_with('airplay')


def test_airplay_waiting_page_never_steals_focus_from_home(controller):
    controller.apps['airplay']=App('airplay','airplay','AirPlay','14',match='uxplay|orgm-home-airplay')
    home, waiting = window('home',1), window('airplay',101)
    waiting['focused']=False
    controller.known_windows={1}
    controller.tree=AsyncMock(return_value={'nodes':[home,waiting]})
    controller.activate=AsyncMock()
    run(controller.reconcile_windows())
    controller.activate.assert_not_called()
    controller.sway.assert_not_called()


def test_new_airplay_audio_selects_the_receiver_once_but_home_remains_respected(controller, monkeypatch):
    controller.apps['airplay']=App('airplay','airplay','AirPlay','14',match='uxplay|orgm-home-airplay')
    controller.tree=AsyncMock(return_value={'nodes':[window('home',1)]})
    controller.audio_streams=AsyncMock(return_value=[{'index':7,'corked':False,'mute':False,'properties':{'application.id':'orgm-home-airplay'}}])
    controller.known_airplay_audio=set()
    controller.activate=AsyncMock()
    command=AsyncMock(return_value='');monkeypatch.setattr('orgm_home.agent.command',command)
    run(controller.reconcile_audio())
    controller.activate.assert_awaited_once_with('airplay')
    assert controller.audio_app=='airplay'
    # A later Home selection does not cause the same live stream to reopen.
    run(controller.reconcile_audio())
    controller.activate.assert_awaited_once()
    command.assert_awaited_once_with('pactl','set-sink-input-mute','7','1')


@pytest.mark.parametrize('action',['reboot','poweroff'])
def test_power_is_scheduled_outside_session_target(controller, monkeypatch, action):
    command=AsyncMock(return_value='')
    monkeypatch.setattr('orgm_home.agent.command',command)
    monkeypatch.setattr('orgm_home.agent.shutil.which',lambda name:'/fixed/bin/'+name)
    assert run(controller.dispatch({'action':action}))=={'accepted':True}
    assert command.call_args.args[0]=='systemd-run'
    assert command.call_args.args[-1]=='/fixed/bin/orgm-home-'+action
    assert '--unit=orgm-home-power' in command.call_args.args


@pytest.mark.parametrize('action,verb',[('spotify-toggle','play-pause'),('spotify-next','next'),('spotify-previous','previous')])
def test_spotify_play_from_home_keeps_home_focused(controller,monkeypatch,action,verb):
    command=AsyncMock(return_value='')
    monkeypatch.setattr('orgm_home.agent.command',command)
    controller.refresh_spotify=AsyncMock()
    controller.active='home'
    run(controller.dispatch({'action':action}))
    command.assert_awaited_once_with('playerctl','--player=spotify',verb)
    controller.sway.assert_not_called()
    assert controller.active=='home'


def test_terminal_paste_uses_ctrl_shift_v(controller,monkeypatch):
    command=AsyncMock(return_value='')
    monkeypatch.setattr('orgm_home.agent.command',command)
    run(controller.enter_text('texto literal',terminal=True))
    controller.native_key.assert_awaited_once_with(47,modifiers=5)


def test_native_pipewire_stream_uses_client_pid_for_audio_focus(controller, monkeypatch):
    spotify_app(controller)
    view=window('browser',80)
    controller.tree=AsyncMock(return_value={'nodes':[view]})
    monkeypatch.setattr(controller,'ancestors',lambda pid:{str(pid)})
    streams=[{'index':1,'client':'21','mute':False,'corked':False,'properties':{'application.name':'Spotify'}},
             {'index':2,'client':'22','mute':True,'corked':False,'properties':{'application.name':'mpv'}}]
    clients=[{'index':21,'properties':{'application.name':'Spotify','application.process.id':'4','pipewire.sec.flatpak':'true','pipewire.sec.pid':'12345'}},
             {'index':22,'properties':{'application.process.id':str(view['pid'])}}]
    async def command(*args,**kwargs):
        if args[-1]=='sink-inputs':return json.dumps(streams)
        if args[-1]=='clients':return json.dumps(clients)
        return ''
    mocked=AsyncMock(side_effect=command)
    monkeypatch.setattr('orgm_home.agent.command',mocked)
    run(controller.reconcile_audio())
    mocked.assert_any_await('playerctl','--player=spotify','pause',check=False)
    mocked.assert_any_await('pactl','set-sink-input-mute','2','0')
    assert controller.audio_app=='browser'
    enriched=run(controller.audio_streams())
    assert enriched[0]['properties']['application.process.id']=='12345'


def test_browser_ok_submits_selected_input(controller, monkeypatch):
    controller.status = AsyncMock(return_value={'app':'browser', 'capabilities':{'keys':True}})
    act = AsyncMock(return_value={'navigation':'input'})
    monkeypatch.setattr('orgm_home.agent.BrowserControl.act', act)
    run(controller.dispatch({'action':'key','key':'ok'}))
    act.assert_awaited_once_with('ok')
    controller.native_key.assert_awaited_once_with(28)


def test_browser_direction_uses_selection_instead_of_native_scroll(controller, monkeypatch):
    controller.status = AsyncMock(return_value={'app':'browser', 'capabilities':{'keys':True}})
    act = AsyncMock(return_value={'navigation':'select'})
    monkeypatch.setattr('orgm_home.agent.BrowserControl.act', act)
    run(controller.dispatch({'action':'key','key':'right'}))
    act.assert_awaited_once_with('right')
    controller.native_key.assert_not_awaited()


def test_active_shortcut_has_no_playback_or_window_side_effects(controller):
    controller.tree = AsyncMock(return_value={'nodes':[window()]})
    controller.playback.resume = AsyncMock()
    controller.spawn = AsyncMock()
    result=run(controller.activate('youtube'))
    assert result['unchanged'] is True
    controller.sway.assert_not_awaited()
    controller.playback.resume.assert_not_awaited()
    controller.mute_application.assert_not_awaited()


def test_youtube_play_targets_actual_owned_mpris_name(controller, monkeypatch):
    controller.status=AsyncMock(return_value={'app':'youtube','capabilities':{'play':True}})
    controller.tree=AsyncMock(return_value={'nodes':[window()]})
    controller.playback.players=AsyncMock(return_value={'chromium.instance3':controller.apps['youtube']})
    command=AsyncMock()
    monkeypatch.setattr('orgm_home.agent.command',command)
    run(controller.dispatch({'action':'key','key':'play'}))
    command.assert_awaited_once_with('playerctl','--player=chromium.instance3','play-pause')


def test_enter_does_not_activate_dom_selection(controller, monkeypatch):
    controller.status=AsyncMock(return_value={'app':'browser','capabilities':{'keys':True}})
    browser=AsyncMock()
    monkeypatch.setattr('orgm_home.agent.BrowserControl.act',browser)
    run(controller.dispatch({'action':'key','key':'enter'}))
    controller.native_key.assert_awaited_once_with(28)
    browser.assert_not_awaited()


def test_search_submits_text_and_native_enter_atomically(controller,monkeypatch):
    controller.status=AsyncMock(return_value={'app':'youtube','capabilities':{'search':True}})
    tool=AsyncMock(return_value='')
    monkeypatch.setattr('orgm_home.agent.command',tool)
    run(controller.dispatch({'action':'search-text','app':'youtube','text':'Música'}))
    tool.assert_not_awaited()
    codes=[c.args[0] for c in controller.native_key.await_args_list]
    assert codes[:2]==[31,30] and codes[-1]==28 and 26 in codes
    assert len(codes)==10


def test_search_rejects_change_of_application(controller):
    controller.status=AsyncMock(return_value={'app':'youtube','capabilities':{'search':True}})
    controller.enter_text=AsyncMock()
    with pytest.raises(ControlError,match='aplicación cambió'):
        run(controller.dispatch({'action':'search-text','app':'spotify','text':'Música'}))
    controller.enter_text.assert_not_awaited()


def test_content_link_opens_the_detected_saved_app(controller,monkeypatch):
    controller.apps['netflix']=App('netflix','chrome','Netflix','4',url='https://www.netflix.com')
    controller.activate=AsyncMock(return_value={'app':'netflix'})
    monkeypatch.setattr('orgm_home.agent.validate_url',AsyncMock(side_effect=lambda url:url))
    async def scenario():
        result=await controller.dispatch({'action':'open-media','url':'https://www.netflix.com/title/81234567?trackId=1'})
        assert result['playback']=='requested'
        controller.activate.assert_awaited_once_with('netflix','https://www.netflix.com/title/81234567')
        assert controller.autoplay_task is not None
        await controller.dispatch({'action':'key','key':'back'})
    controller.status=AsyncMock(return_value={'app':'netflix','capabilities':{'keys':True}})
    run(scenario())
    assert controller.autoplay_task is None


def test_invalid_content_does_not_activate_or_close_anything(controller):
    controller.activate=AsyncMock()
    with pytest.raises(ControlError):run(controller.dispatch({'action':'open-media','url':'https://evil.test/title/81234567'}))
    controller.activate.assert_not_awaited()
    controller.sway.assert_not_awaited()


def test_browser_fallback_opens_browser_without_autoplay(controller,monkeypatch):
    url='https://redirectus.net/us/us.html?p=us&id=1817'
    controller.activate=AsyncMock(return_value={'app':'browser'})
    monkeypatch.setattr('orgm_home.agent.validate_url',AsyncMock(return_value=url))
    result=run(controller.dispatch({'action':'open-media','url':url}))
    controller.activate.assert_awaited_once_with('browser',url)
    assert result['playback']=='manual'
    assert controller.autoplay_task is None


@pytest.mark.parametrize('enabled',[False,True])
def test_external_power_preserves_internal_display(controller,monkeypatch,tmp_path,enabled):
    from orgm_home.display_power import off_marker
    monkeypatch.setenv('XDG_RUNTIME_DIR',str(tmp_path))
    monkeypatch.setattr('orgm_home.agent.command',AsyncMock(return_value=json.dumps([
        {'name':'eDP-1','active':True}, {'name':'HDMI-A-1','active':True}
    ])))
    result=run(controller.dispatch({'action':'external-display','enabled':enabled}))
    assert result['external_display']=={'connected':True,'enabled':enabled}
    assert off_marker().exists() is (not enabled)
    controller.sway.assert_awaited_once_with(f"output HDMI-A-1 power {'on' if enabled else 'off'}")


@pytest.mark.parametrize('enabled',[None,0,1,'off'])
def test_external_power_rejects_invalid_input(controller,enabled):
    with pytest.raises(ControlError):
        run(controller.dispatch({'action':'external-display','enabled':enabled}))
    controller.sway.assert_not_called()


def test_external_power_rejects_missing_monitor(controller,monkeypatch,tmp_path):
    monkeypatch.setenv('XDG_RUNTIME_DIR',str(tmp_path))
    monkeypatch.setattr('orgm_home.agent.command',AsyncMock(return_value='[]'))
    with pytest.raises(ControlError):
        run(controller.dispatch({'action':'external-display','enabled':False}))
    controller.sway.assert_not_called()


def test_external_power_restores_preference_if_sway_fails(controller,monkeypatch,tmp_path):
    from orgm_home.display_power import off_marker
    monkeypatch.setenv('XDG_RUNTIME_DIR',str(tmp_path))
    monkeypatch.setattr('orgm_home.agent.command',AsyncMock(return_value='[{"name":"HDMI-A-1","active":true}]'))
    controller.sway=AsyncMock(side_effect=ControlError('Sway unavailable'))
    with pytest.raises(ControlError):
        run(controller.dispatch({'action':'external-display','enabled':False}))
    assert not off_marker().exists()


def test_touch_always_on_persists_without_changing_background(controller,monkeypatch):
    from orgm_home.preferences import read_touch_always_on, read_background
    tool=AsyncMock(return_value='')
    monkeypatch.setattr('orgm_home.agent.command',tool)
    run(controller.dispatch({'action':'background','id':'bosque'}))
    assert not read_touch_always_on(controller.state_dir)
    assert run(controller.dispatch({'action':'touch-always-on','enabled':True}))=={'touch_always_on':True}
    tool.assert_awaited_once_with('systemctl','--user','restart','orgm-home-idle')
    # A newly constructed agent observes the saved preference.
    restarted=Controller(controller.settings)
    assert read_touch_always_on(restarted.state_dir)
    assert read_background(restarted.state_dir)=='bosque'
    run(controller.dispatch({'action':'touch-always-on','enabled':False}))
    assert not read_touch_always_on(restarted.state_dir)
    assert read_background(restarted.state_dir)=='bosque'


@pytest.mark.parametrize('enabled',[None,0,1,'true'])
def test_touch_always_on_rejects_invalid_mode(controller,monkeypatch,enabled):
    tool=AsyncMock()
    monkeypatch.setattr('orgm_home.agent.command',tool)
    with pytest.raises(ControlError):
        run(controller.dispatch({'action':'touch-always-on','enabled':enabled}))
    tool.assert_not_called()


@pytest.mark.parametrize('previous',[True,False])
def test_touch_mode_failure_restores_saved_mode(controller,monkeypatch,previous):
    from orgm_home.preferences import write_touch_always_on, read_touch_always_on
    write_touch_always_on(controller.state_dir,previous)
    monkeypatch.setattr('orgm_home.agent.command',AsyncMock(side_effect=ControlError('No session')))
    with pytest.raises(ControlError):
        run(controller.dispatch({'action':'touch-always-on','enabled':not previous}))
    assert read_touch_always_on(controller.state_dir) is previous


def test_keyboard_text_is_bound_to_window_and_expiry(controller,monkeypatch):
    import time
    layout={'view':42,'output':'HEADLESS-1'}
    controller.screen_context=AsyncMock(return_value=layout)
    controller.remote_editor={'token':'b'*32,'layout':layout,'app':'browser','field':'dom-key','created':time.monotonic()}
    keyboard=AsyncMock(return_value={'sent':True})
    monkeypatch.setattr('orgm_home.agent.BrowserControl.keyboard',keyboard)
    request={'action':'keyboard-text','editor':'b'*32,'text':'Hola áñ','submit':True}
    run(controller.dispatch(request));keyboard.assert_awaited_once_with('dom-key','Hola áñ',True)
    controller.screen_context.return_value={'view':99,'output':'HEADLESS-1'}
    with pytest.raises(ControlError,match='aplicación cambió'):run(controller.dispatch(request))
    assert keyboard.await_count==1
    controller.remote_editor={'token':'b'*32,'layout':layout,'app':'browser','field':'dom-key','created':time.monotonic()-301}
    with pytest.raises(ControlError,match='campo cambió'):run(controller.dispatch(request))
    assert keyboard.await_count==1


def test_keyboard_metadata_uses_fullscreen_geometry_without_values(controller,monkeypatch):
    focused={**window('browser'),'fullscreen_mode':1}
    controller.tree=AsyncMock(return_value={'nodes':[focused]})
    controller.screen_context=AsyncMock(return_value={'view':42,'output':'HEADLESS-1'})
    field={'id':'dom-key','type':'password','x':200,'y':100,'width':400,'height':40,'value':'not-for-the-remote'}
    monkeypatch.setattr('orgm_home.agent.BrowserControl.keyboard',AsyncMock(return_value={'focused':field,'fields':[field]*100,'viewport':{'width':1000,'height':500}}))
    result=run(controller.keyboard_context(include_fields=True))
    assert result['fields'][0]['x']==.2 and result['fields'][0]['width']==.4
    assert len(result['fields'])==32 and len(json.dumps(result).encode())<16384
    assert result['editor']['type']=='password' and 'not-for-the-remote' not in json.dumps(result)
    first=result['editor']['token']
    assert run(controller.keyboard_context())['editor']['token']==first


def test_native_search_rejects_untypable_text_before_touching_the_app(controller):
    controller.status=AsyncMock(return_value={'app':'youtube','capabilities':{'search':True}})
    with pytest.raises(ControlError,match='caracteres'):
        run(controller.dispatch({'action':'search-text','app':'youtube','text':'漢字'}))
    controller.native_key.assert_not_awaited()


def test_keyboard_detection_does_not_cancel_pending_content(controller):
    from unittest.mock import Mock
    controller.autoplay_task=Mock()
    controller.keyboard_context=AsyncMock(return_value={'app':'youtube','editor':None})
    run(controller.dispatch({'action':'keyboard-context'}))
    assert controller.autoplay_task is not None
    controller.autoplay_task.cancel.assert_not_called()


def test_previous_app_toggles_open_sources_and_returns_from_home(controller, monkeypatch):
    monkeypatch.setattr('orgm_home.agent.command', AsyncMock(return_value=''))
    views = [window('home', 1), window('youtube', 2), window('browser', 7)]
    controller.tree = AsyncMock(return_value={'nodes': views})
    controller.spawn = AsyncMock()

    def focus(app):
        for view in views:
            view['focused'] = view['name'] == app
        return run(controller.status())

    assert focus('home')['previous_app'] is None
    assert focus('youtube')['previous_app'] is None
    assert focus('browser')['previous_app'] == 'youtube'
    assert run(controller.dispatch({'action': 'previous-app'}))['app'] == 'youtube'
    focus('youtube')
    assert run(controller.dispatch({'action': 'previous-app'}))['app'] == 'browser'
    focus('browser')
    assert focus('home')['previous_app'] == 'browser'
    assert run(controller.dispatch({'action': 'previous-app'}))['app'] == 'browser'
    controller.spawn.assert_not_called()
    assert not any('kill' in call.args[0] for call in controller.sway.call_args_list)


def test_previous_app_skips_closed_sources_and_repeated_focus(controller, monkeypatch):
    monkeypatch.setattr('orgm_home.agent.command', AsyncMock(return_value=''))
    for app in ['youtube', 'browser', 'browser']:
        controller.select_app(app)
    assert controller.app_history == ['youtube', 'browser']
    controller.tree = AsyncMock(return_value={'nodes': [window('browser')]})
    controller.spawn = AsyncMock()
    assert run(controller.status())['previous_app'] is None
    with pytest.raises(ControlError) as error:
        run(controller.dispatch({'action': 'previous-app'}))
    assert error.value.status == 409
    controller.spawn.assert_not_called()
    controller.sway.assert_not_called()


def test_previous_app_records_successful_activation_without_status_poll(controller):
    controller.tree = AsyncMock(return_value={'nodes': [{**window('browser', 7), 'focused': False}]})
    controller.select_app('youtube')
    run(controller.activate('browser'))
    assert controller.previous_app(['youtube', 'browser']) == 'youtube'


def test_wifi_button_reuses_the_networkmanager_application(controller):
    controller.apps['wifi'] = App('wifi','terminal','Wi-Fi','24',match='orgm-home-wifi')
    controller.tree = AsyncMock(return_value={'nodes':[window('wifi',24)]})
    controller.spawn = AsyncMock()
    assert run(controller.dispatch({'action':'wifi-open'}))['app']=='wifi'
    controller.spawn.assert_not_called()


def test_wifi_launches_nmtui_without_credentials_or_shell(controller):
    controller.apps['wifi'] = App('wifi','terminal','Wi-Fi','24',match='orgm-home-wifi')
    controller.find = AsyncMock(side_effect=[None,window('wifi',24)])
    controller.tree = AsyncMock(return_value={'nodes':[window('home',1)]})
    controller.spawn = AsyncMock()
    controller.pause_previous = AsyncMock()
    run(controller.dispatch({'action':'wifi-open'}))
    args=controller.spawn.await_args.args[0]
    assert args[-2:]==['nmtui','connect'] and args[0]=='kitty'
    assert args[args.index('--class')+1]=='orgm-home-wifi'
    controller.sway.assert_any_await('[con_id=24] fullscreen enable')


@pytest.mark.parametrize('action',['wifi-connect','wifi-reconnect','wifi-scan','wifi-status'])
def test_retired_custom_wifi_actions_are_not_available(controller,action):
    with pytest.raises(ControlError):
        run(controller.dispatch({'action':action,'ssid':'Do not connect','password':'not-used'}))


def test_network_settings_never_generate_background_preview(controller,monkeypatch):
    controller.apps['wifi']=App('wifi','terminal','Wi-Fi','24',match='orgm-home-wifi')
    controller.tree=AsyncMock(return_value={'nodes':[window('wifi',24),window('browser',7)]})
    capture=AsyncMock();monkeypatch.setattr('orgm_home.agent.capture',capture)
    run(controller.refresh_media())
    assert [call.args[0] for call in capture.await_args_list]==['browser']
