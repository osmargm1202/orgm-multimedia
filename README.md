# ORGM Home

Launcher multimedia y mando web para una sesión Sway dedicada. Fase 1 del [plan original](docs/phase1-plan.md).

El inicio de la pantalla local sigue una referencia cinematográfica del usuario: navegación lateral, pestañas, 22 portadas locales, capturas de ventanas abiertas y Spotify con Play/Pausa sin abandonar el menú. Los navegadores vinculados de teléfono y escritorio abren el mando. Los prompts de las portadas están en [docs/service-covers.md](docs/service-covers.md).

Spotify continúa en Inicio y en aplicaciones silenciosas; se pausa cuando la fuente seleccionada empieza a reproducir audio. Las capturas se obtienen por identificador de ventana con `grim -T`, incluso si están en otro workspace, sin cambiar el foco. Se almacenan en el directorio privado del servicio y requieren vinculación para descargarlas por la API.

El catálogo añade AirPlay/UxPlay, Kitty, Disney+, Prime Video, Immich en fotos.or-gm.com, Claude en claude.ai, ChatGPT, Uber Eats, Twitch y Kick. Kitty se ejecuta como media; no recibe privilegios de administrador. El pegado usa Ctrl+Shift+V en la terminal. Las cuentas de cada webapp se vinculan manualmente en su perfil independiente.

Wi-Fi abre `nmtui connect` en Kitty a pantalla completa: permite elegir una red y activar o desactivar conexiones. Usa Tab, flechas y Enter, también con el teclado táctil. El launcher no recibe contraseñas: NetworkManager las solicita y guarda. Cerrar esta ventana conserva la conexión; desactivarla puede cortar el mando y SSH hasta reconectar desde la laptop. La aplicación «Wi-Fi» y el botón de la barra táctil abren la misma ventana, sin duplicarla.

AirPlay se inicia desde su tarjeta y anuncia el nombre configurado por NixOS. Requiere la misma red local; Jarq permite los puertos TCP/UDP 7000–7002 desde 10.0.0.0/24 y usa Avahi para descubrimiento. El receptor se cierra con la X. Referencia del servidor: [FDH2/UxPlay](https://github.com/FDH2/UxPlay).

Las tarjetas de «Abiertas en tu sala» tienen una X independiente para cerrar esa
aplicación y sus ventanas desde Inicio. El foco de las demás fuentes se conserva;
si se cierra la fuente que estaba en pantalla, vuelve a Inicio. Cerrar Spotify
termina también su sandbox para que no quede audio sin ventana. La X de la barra
superior sigue cerrando únicamente la página actual.

El botón **Apagar** del encabezado abre Encendido, tanto en el dashboard como
en el mando web. La barra superior nativa también ofrece el símbolo de encendido.
Apagar y Reiniciar requieren una segunda confirmación; Cancelar conserva la
aplicación en pantalla. El helper sale de Wayland antes de solicitar la operación
a logind. Suspender permanece deshabilitado por el perfil.

## Rendimiento y CPU

Si la CPU total se mantiene en **80% o más durante 60 segundos**, se termina
la última fuente elegible que quedó en segundo plano. La aplicación activa,
Inicio, Spotify, terminales y AirPlay quedan protegidos. La fuente debe llevar
al menos 30 segundos en segundo plano; se cierra como máximo una por minuto.
Se vuelve a comprobar el foco justo antes de actuar. Chrome/mpv terminan solo
su familia de procesos del mismo usuario, comprobando el inicio del PID para
evitar reutilizaciones; Flatpak recibe su identificador fijo. Las sesiones web
conservan sus perfiles, pero el contenido no guardado de la fuente cerrada se
puede perder. El mando avisa del cierre y el journal registra su motivo.

Las 22 portadas y cinco fondos usan WebP: 54,1 MB de PNG pasan a 1,1 MB, con
portadas de hasta 640×400. Los originales y sus prompts se conservan en el
historial/procedencia documentada. `python3 scripts/asset_manifest.py` actualiza
las versiones de URL tras editar assets. Nginx sirve `/static/` directamente
con sendfile, caché de archivos y compresión; los recursos versionados admiten
caché immutable de un año. FastAPI aplica la misma política al acceso local,
ETag/revalidación y gzip. HTML, sesiones, controles y capturas privadas conservan
`no-store`. El cambio de versión evita reutilizar CSS/JS antiguos tras desplegar.

Las capturas se refrescan cada veinte segundos cuando Inicio o el catálogo
remoto las necesitan. Se omiten al ver una aplicación sin catálogo visible y
durante presión alta de CPU. Se conservan las últimas capturas disponibles.

## Mando desde el teléfono o el escritorio

Después de vincular el navegador, la vista inicial es **Mando**, con navegación
inferior a **Mando**, **Aplicaciones** y **Opciones**. Mando muestra la aplicación
que está en la pantalla de Jarq y ofrece flechas, OK, Inicio, Atrás, teclado,
volumen y silencio. **Inicio** lleva la pantalla real al menú de Jarq; cambiar
entre las tres vistas del navegador solo cambia la interfaz del mando. Al abrir
una aplicación desde el catálogo, el navegador vuelve automáticamente a Mando.

En Inicio, las flechas del mando recorren los controles del dashboard de Jarq:
un borde claro señala la selección y OK la activa. Al volver a Inicio se recupera
la última aplicación seleccionada; las tarjetas fuera de vista se desplazan
automáticamente. Las teclas se resuelven en el kiosk sin reenviarlas a la API.

En páginas web, **Siguiente elemento** envía Tab y **Anterior** envía Shift+Tab;
OK activa el elemento seleccionado. No todas las páginas responden a las
flechas: estos controles permiten recorrer sus enlaces y campos. Para escribir,
seleccionar primero el campo de destino y abrir **Teclado**. Los controles se
habilitan según la conexión y las capacidades de la aplicación; no hay mouse
virtual. AirPlay conserva el control de reproducción en el dispositivo emisor.

**Cambiar app** abre un selector de aplicaciones ya abiertas, señala cuál está
en pantalla y ofrece una X independiente para cerrar cada una. Elegir una cambia
directamente a su ventana sin pasar por Inicio. No inicia aplicaciones cerradas:
`POST /api/apps/{id}/switch` responde 409 si la fuente ya no está abierta. Para
iniciar otra, usar **Abrir otra aplicación**. Abrir o cerrar el selector no cambia
la fuente que está en pantalla.

El kiosk local conserva el dashboard con categorías laterales y un único acceso
a Opciones. Sus controles de audio, Atrás y teclado acompañan a la música; las
flechas y OK pertenecen al mando remoto.

## Desde el teléfono

En YouTube, conecta el teléfono al mismo Wi-Fi y selecciona **ORGM Jarq · YouTube**
en Transmitir. El servicio `orgm-home-cast` anuncia DIAL por UDP 1900 y ofrece su
entrada HTTP en TCP 8766, incluso con VacuumTube cerrado. Una solicitud de inicio
abre/enfoca YouTube mediante la API autenticada y entrega el emparejamiento a su
receptor nativo. Las consultas de estado no cambian el foco. La compatibilidad
final con Android/iOS se comprueba con un teléfono real.

El servicio corre con un usuario dinámico diferente de `media`, recibe la clave
por `LoadCredential` y solo permite la LAN declarada, rutas fijas de YouTube y
cuerpos limitados. La política de salida privada de `media` permanece intacta;
no se abren los puertos variables de VacuumTube ni se publica DIAL por Internet.
Variables: `ORGM_DIAL_NETWORKS` contiene las subredes IPv4 autorizadas y
`ORGM_DIAL_NAME` el nombre anunciado. VacuumTube necesita Device Discoverability
activado; viene activado en la instalación comprobada de Jarq.

El mando de Jarq se abre exclusivamente en **https://home.or-gm.com**, con
Tailscale conectado. El nombre resuelve a su IP Tailscale; escribir las IP LAN o
Tailscale en el navegador no sirve el multimedia. Nginx rechaza esos hosts y los
nombres desconocidos, y HTTP del dominio redirige a HTTPS. El certificado ACME
se valida por DNS de Cloudflare y se renueva automáticamente. La API loopback
interna y DIAL conservan sus puertos privados para el launcher y YouTube.

UxPlay recibe video directo de YouTube con `-hls`. Al aparecer una ventana nativa
de video AirPlay, el launcher muestra esa fuente automáticamente; la pantalla de
espera y los popups web en segundo plano no cambian el foco. El receptor arranca
con la sesión; cerrarlo con la X lo detiene hasta volver a abrir AirPlay.

**Max:** Opciones → Desde el teléfono permite enviar un enlace HTTPS de
`max.com` o `hbomax.com` a su webapp, usando el perfil y la sesión de Max en Jarq.
Requiere un mando vinculado. No emula un Chromecast ni un receptor certificado
para contenido protegido; iniciar sesión y reproducir siguen dependiendo de Max.

Un único proceso FastAPI sirve HTML, CSS, JavaScript y la API. Un agente de la sesión `media` ejecuta una lista fija de acciones por socket Unix privado y verifica el UID del cliente. No hay base de datos, runtime Node ni túnel adicional.

## Instalación NixOS

La infraestructura vive en [`osmargm1202/nixos`](https://github.com/osmargm1202/nixos): output `jarq-multimedia`, módulo `nixos/profiles/multimedia.nix` y catálogo `nixos/profiles/multimedia/apps.nix`. Este repositorio contiene la aplicación y su empaquetado Python/Nix. El input NixOS fija una revisión de esta fuente.

El perfil crea `media` sin sudo y conserva el administrador `jarq`. greetd inicia Sway, importa las variables reales al gestor systemd de usuario y arranca agente, kiosk y seguimiento HDMI. El servidor web vive en un servicio de sistema independiente. Chrome conserva un perfil por servicio en `~media/.local/share/orgm-home/chrome`.

```bash
nix build .#nixosConfigurations.jarq-multimedia.config.system.build.toplevel
sudo ./result/bin/switch-to-configuration switch
```

Revisar antes el hardware y los cambios de servicios de la máquina concreta. La configuración en ejecución de Jarq puede provenir de un checkout distinto. El cambio sustituye su sesión gráfica; las generaciones previas deben conservarse para rollback.

## Vincular un mando

En **https://home.or-gm.com**, escribe un nombre reconocible y toca
**Solicitar permiso**. En el centro de la pantalla táctil de Jarq aparece
«¿Autorizar este mando?», con nombre, navegador y botones **No, rechazar** y
**Sí, autorizar**. Aparece sobre cualquier aplicación, sin cambiar la fuente;
la pantalla interna despierta para mostrarlo. La solicitud vence en dos minutos.
No hay códigos que copiar ni aprobación desde otro mando remoto.

Tras aceptar, el navegador recibe una cookie firmada HttpOnly, Secure y SameSite
Strict. El registro `/var/lib/orgm-home/devices.json` conserva los dispositivos
entre reinicios, con modo 0600 y sin claves de navegador. En Jarq, **Opciones →
Administración → Dispositivos autorizados** permite revocar uno por uno; el
siguiente intento de control devuelve 401. Revocar requiere confirmación local.
Borrar cookies, usar otro navegador o dejar que el navegador caduque la cookie
requiere solicitar permiso de nuevo. La cookie se renueva al volver a abrir el
mando; no se promete persistencia fuera de las políticas del navegador.

La clave interna `/var/lib/orgm-home/control-token` solo autentica clientes
loopback del launcher y de DIAL; ya no permite entrar por el dominio público.
Las cookies antiguas del sistema de códigos dejan de ser válidas al actualizar.
La aprobación local requiere además cookie local, Host loopback, conexión
loopback, Origin exacto y CSRF. El Host público a través del proxy no adquiere
privilegios locales. El backend tiene un único worker; el registro se actualiza
atómicamente. La API no registra peticiones ni secretos en sus URLs.

Para invalidar todas las credenciales, se puede reemplazar la clave interna por
un valor aleatorio de al menos 32 caracteres, conservar propietario media y modo
0600 y reiniciar API, kiosk y DIAL. La clave no pertenece al repositorio ni al
Nix store.

## Red y Cloudflare Access

Por defecto la API escucha **solo 127.0.0.1:8765**. Para probar remotamente sin publicar:

```bash
ssh -L 8765:127.0.0.1:8765 jarq@jarq
# Abrir http://127.0.0.1:8765 en ese mismo cliente.
```

El modo público requiere, además de vincular el mando, un JWT Cloudflare Access firmado y válido para la audiencia e issuer configurados. En Jarq, `https://home.or-gm.com` apunta a la IP Tailscale. El firewall limita HTTP(S) a Tailscale y las redes de receptores declaradas; Nginx sirve la interfaz exclusivamente para ese dominio y la autenticación usa aprobación local y CSRF. `ORGM_REQUIRE_ACCESS=false` se configura exclusivamente para ese modo privado; nunca deshabilitarlo en un origen publicado por Internet. Sin configuración, el control público responde 503. El hostname no demuestra que Access esté habilitado: verificar la política de usuarios en Cloudflare antes de anunciar la publicación.

Un administrador crea `/var/lib/orgm-home/access.env`, propietario root, modo 0600:

```dotenv
ORGM_ACCESS_TEAM=https://NOMBRE.cloudflareaccess.com
ORGM_ACCESS_AUD=AUDIENCIA_DE_LA_APLICACION
ORGM_ACCESS_EMAILS=familiar1@example.com,familiar2@example.com
```

Reiniciar `orgm-home.service`. Estos valores se toman de la aplicación Access real; no adivinarlos. La lista de correos restringe adicionalmente la autorización en el origen. [Validación oficial de JWT](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/).

Si Nginx existente está en el mismo Jarq, `orgm.multimedia.nginx = true` proporciona el virtualhost loopback 127.0.0.1:8085 para reutilizar el túnel. Ver [ejemplo de proxy](docs/nginx.conf). Si el proxy reside en otra máquina, configurar un listener en una IP LAN/VPN concreta y un firewall limitado a ese proxy; el perfil no abre 8765 en toda la red. Inspeccionar primero el despliegue existente y conservar sus otros hosts. No copiar credenciales de cloudflared a este repositorio.

El backend exige cookie firmada, token CSRF y Origin exacto para mutaciones; aplica límites de peticiones, cuerpo y texto. No confía en `X-Forwarded-*` como autenticación. No recibe comandos de shell. Los enlaces aceptan únicamente HTTP(S), puertos 80/443 y resoluciones públicas. El perfil añade filtrado nftables de conexiones nuevas de media hacia redes privadas para cubrir redirecciones y DNS rebinding. Esa política puede limitar Spotify Connect en LAN; comprobarlo y documentar cualquier excepción concreta antes de ampliarla.

## Aplicaciones y controles

- VacuumTube y Spotify se instalan desde Flathub con reintento systemd. Los commits Flatpak no están fijados; Chrome y las dependencias Python sí siguen la revisión nixpkgs del perfil.
- Netflix, Max y Crunchyroll usan Chrome con perfiles independientes. El inicio de sesión comercial es manual; DRM, resolución y reproducción requieren aceptación en el hardware real.
- El agente busca marcas/app_id/clase en el árbol Sway, reutiliza ventanas y conserva workspaces. Home no las cierra. Cerrar termina solo la ventana seleccionada.
- La barra táctil superior incluye una X para cerrar la página/ventana actual. Al cerrar una ventana adicional se recupera la original de esa webapp; si era la última, se vuelve a Inicio. Las ventanas nuevas de la webapp en uso se muestran en fullscreen. Una página de una aplicación en segundo plano no cambia la fuente seleccionada.
- El segundo botón de la barra táctil abre **Cambiar de aplicación** sobre la aplicación actual sin quitarle el foco. El panel muestra solo fuentes abiertas, marca **En pantalla** y permite elegir otra directamente. Su X cierra el selector; la X de la barra sigue cerrando la página actual. Para abrir una aplicación cerrada, volver a Inicio.
- Al plegar la barra con la flecha hacia arriba queda una flecha gris hacia abajo, sobre fondo semitransparente arriba a la izquierda. Esa flecha recupera los controles; tocar el contenido no anula el plegado manual.
- Un motor Wayland persistente con mapa español introduce las teclas. El perfil conserva el parche local de keycodes para la compatibilidad de wtype con Chrome ([referencia upstream](https://github.com/atx/wtype/pull/74)). El texto usa una selección Wayland temporal y un atajo con códigos físicos estables; se borra esa selección al terminar. La prueba real verifica acentos, signos, emojis y otros alfabetos sin basarse únicamente en el exit code. Spotify usa MPRIS; mpv su socket propio. Chrome usa teclas de mejor esfuerzo, sin inventar estado de reproducción.
- Al cambiar se intenta pausar con MPRIS/mpv y silenciar únicamente los streams Pulse que se puedan atribuir a la app anterior. Si no se confirma, se devuelve un aviso. La reanudación de una app pausada es explícita con Play.
- El puntero remoto está deshabilitado y su endpoint responde 409. No se instala uinput/ydotoold en fase 1.
- Copiar archivos a `/home/media/Videos`, legibles por media. La lista es plana, limita extensiones/cantidad y rechaza symlinks y rutas arbitrarias.

## Desarrollo y pruebas

```bash
uv sync --locked --extra test
uv run pytest -q
```

Para ejecutar la UI se necesita un catálogo con el formato del módulo NixOS y un archivo de clave fuera del repositorio:

```bash
export ORGM_CATALOG=/ruta/apps.json
export ORGM_TOKEN_FILE=/ruta/privada/control-token
export ORGM_AGENT_SOCKET=/ruta/privada/agent.sock
uv run orgm-home
# En la sesión Sway real del usuario media, con las mismas rutas:
uv run orgm-home-agent
```

La UI mostrará sesión no disponible mientras no exista un agente conectado. Un health HTTP 200 verifica el proceso web, no la pantalla ni el audio.

## Estado de aceptación

Las pruebas unitarias verifican autenticación, CSRF, límites de entrada, allowlists, URL/destinos privados, HDMI y reutilización de ventanas. `tests/browser_smoke.py` prueba la UI con un agente simulado; `tests/session_smoke.py` usa Sway, Chrome y wtype reales en una sesión aislada. El check NixOS `multimedia-boot` verifica greetd autologin, kiosk, nftables, reinicios de servicios y retorno al inicio tras apagar/arrancar una VM. No certifican el hardware de Jarq, HDMI hotplug físico, cuentas comerciales, DRM, teléfono ni la configuración externa de Cloudflare. Registrar esas comprobaciones en el informe de despliegue de NixOS antes de marcar Fase 1 aceptada.


## Pantallas y control táctil fijo

La indicación final del usuario fija duplicación a 1080p: `eDP-1` permanece como fuente táctil y `HDMI-A-1` muestra su copia mediante wl-mirror. Las aplicaciones y workspaces 1–12 permanecen en la pantalla interna; el espejo ocupa exclusivamente el workspace 99 del HDMI. El proyector se reconecta automáticamente y, al retirarlo, la laptop conserva la sesión. Se prioriza audio HDMI cuando está disponible.

La barra de símbolos aparece arriba al tocar, con Inicio, Cambiar de aplicación, Atrás, cerrar página, volumen, mute, teclado y ocultar controles. Se retira tras ocho segundos; si se pliega manualmente, queda una flecha para recuperarla. El teclado español conserva el foco de la aplicación. Se reutilizan el layout y el motor existentes, bajo GPL, con una superficie Quickshell dedicada. Opciones se abre desde Inicio y muestra cinco fondos y Administración para Voltear, reiniciar el launcher y reiniciar el equipo. El reinicio requiere confirmación en la interfaz y la autorización de logind se limita a `media` en este perfil.

El agente reconcilia el mute de los flujos de audio de cada aplicación para recuperar flujos tardíos que PipeWire restauró silenciados; respeta el mute global del usuario. Atrás usa códigos físicos del motor de teclado: Alt+Izquierda para páginas web y Escape para navegación nativa. El nuevo catálogo añade Poki, StreamEast, la web oficial NBA y RetroArch; no incluye juegos ni ROMs.

La política de luz pertenece a NixOS: 20% a los 20 segundos y cero al minuto. Además se apaga la retroiluminación con `bl_power=4`, manteniendo activas la salida eDP y su copia HDMI. Actividad restaura `bl_power=0`, brillo 100% y controles. La preferencia de fondo y la rotación se conservan en el estado de `media`.

El inicio muestra todo el catálogo en una banda deslizable y las categorías viven en el lateral. Wi-Fi, fondos y administración tienen vistas independientes. Spotify ofrece anterior, Play/Pausa y siguiente sin cambiar el foco. Los reproductores MPRIS se asocian a su aplicación mediante el PID de D-Bus y el cgroup de Flatpak: al salir se pausan todos los videos en segundo plano, y al volver solo se reanudan las pausas realizadas por el launcher. Una pausa manual se conserva.

El selector Wi-Fi QML anterior y sus acciones de contraseñas se retiraron. Los perfiles se administran con NetworkManager; en la sesión multimedia `media` tiene permiso para editarlos sin contraseña administrativa. No se concede sudo. Se conserva el sondeo persistente de la barra táctil que ya estaba instalado en Jarq.

## Enviar un video de YouTube a Jarq

En el mando, **YouTube en Jarq** permite pegar un enlace y tocar **Enviar**.
También se puede abrir un enlace rápido, por ejemplo:

```text
https://home.or-gm.com/youtube/link/?key=https://www.youtube.com/shorts/pM9H2Pvr_-s
```

Al abrirlo mediante una navegación explícita, un navegador autorizado envía el
video automáticamente. Si aún no está vinculado, primero solicita permiso y se
acepta en Jarq. Una vista previa, un iframe o una petición GET por sí sola no
cambian la reproducción. La acción usa el POST autenticado con cookie y CSRF;
`key` contiene el enlace del video, no una credencial.

En **ORGM y Envy**, **Win+Alt+Y** envía el texto seleccionado directamente por
HTTPS a la API de Jarq, sin abrir el navegador ni cambiar la ventana del equipo
que envía. El atajo tiene su propia autorización, independiente del navegador.
La primera vez aparece en Jarq «ORGM · atajo YouTube» o «ENVY · atajo YouTube»;
al aceptarla, su cookie queda guardada en
`~/.local/state/orgm-home/youtube-send/device.cookies` con modo 0600 y directorio
0700. Cada equipo conserva su propia identidad hasta que se revoque el permiso.

No hace falta copiar el enlace primero. El atajo lee exclusivamente PRIMARY y
rechaza selecciones inválidas antes de conectar o pedir permiso; no recurre a un
video anterior del portapapeles. No repite un envío cuyo resultado se desconoce
por un timeout. No se leen cookies de navegadores ni se copia el secreto de la
sala. Tailscale sigue siendo necesario para el dominio actual.

En **Administración → Dispositivos autorizados**, cada atajo aparece como un
mando independiente y se puede revocar por separado. Si se revoca, el próximo
uso solicita autorización de nuevo. Para autorizar sin enviar ningún video:

```bash
orgm-send-youtube --pair
```

Se admiten enlaces HTTPS de `youtube.com/watch?v=…`, `youtu.be/…`, Shorts, live y
embed, con un único identificador de video de once caracteres. Se conserva un
inicio `t`/`start` válido y se eliminan seguimiento y listas. Texto adicional,
dominios parecidos, canales, listas sin video e identificadores ambiguos se
rechazan antes de enfocar o abrir la aplicación. La misma validación se utiliza
en el atajo, la API y el agente.

VacuumTube recibe el enlace mediante su interfaz nativa documentada y reutiliza
la instancia abierta. Una cuenta sin seleccionar o una restricción de YouTube
pueden requerir intervención en la sala; «Enviado» confirma que se entregó la
orden, no que un video externo haya terminado de cargar.

Para comprobar la petición POST de un enlace sin enviarlo ni crear credenciales:

```bash
orgm-send-youtube --url 'https://youtu.be/pM9H2Pvr_-s' --dry-run
```

## Navegación del mando por servicio

El mando incluye accesos permanentes a YouTube, Netflix, Disney+, HBO Max,
Crunchyroll y Spotify, además de Buscar y Play/Pausa. Las webapps Chrome usan
selección espacial del DOM: las flechas eligen elementos, dibujan un borde azul,
y desplazan la selección a la vista; OK activa el elemento. En un campo de texto,
OK envía Enter. Tab/Shift+Tab siguen disponibles como alternativa.

Los selectores y dominios por servicio están en
`orgm_home/navigation/profiles.json`; el motor compartido está en `control.js`.
No se envía JavaScript desde el mando. Chrome abre DevTools en un puerto fijo por aplicación
solo en localhost y dentro de su perfil independiente; el agente elige únicamente
la página enfocada. Los dominios de servicios se comprueban antes de actuar.
Las ventanas ya abiertas necesitan cerrarse y abrirse una vez para añadir ese
canal, conservando su perfil y sesión.

YouTube conserva la navegación TV de VacuumTube y su tecla S para buscar.
Spotify conserva MPRIS para Play/Pausa y Ctrl+L para buscar; allí las flechas
recorren controles nativos con Tab/Shift+Tab, sin selección geométrica del DOM.
Buscar enfoca la barra del propio mando; al enviar, se abre el buscador de la
app actual y se introduce la consulta con Enter.
Los controles Chrome comprueban selectores específicos y, para reproducción,
un elemento multimedia cargado. Si no encuentran el control, muestran un error;
no envían espacio a ciegas. Un reproductor en iframe externo requiere integración
adicional y no queda certificado por las pruebas de DOM del documento principal.

Pendientes y aceptación: [docs/remote-navigation.md](docs/remote-navigation.md).

Los seis accesos del mando usan logos. Tocar el servicio que ya está en pantalla
no cambia el foco ni la reproducción; un servicio abierto se selecciona mediante
Cambiar app. La barra de entrada permanece en el mando y en Pantalla ligera:
busca en la app o escribe en el campo web seleccionado. Sustituye la pantalla
genérica de texto; videos locales mantiene su vista propia.
Los detalles y límites del teclado móvil están en [docs/phone-keyboard.md](docs/phone-keyboard.md). YouTube resuelve
su nombre MPRIS real por el proceso/cgroup de VacuumTube en vez de asumir que se
llama VacuumTube.

En smartphone, el mando tiene una carcasa propia de grafito, cruceta circular y
teclas con relieve al pulsar, con los seis logos a color. Escritorio conserva los
botones planos. El diseño se describe en `docs/design-handset.md`.

## Win+Alt+Y para varios servicios

El atajo ahora reconoce contenido de YouTube, Netflix, Disney+, Max, Crunchyroll,
Prime Video y Spotify. Conserva el permiso guardado y envía directamente por HTTPS.
Reutiliza la webapp o aplicación nativa y solicita reproducción cuando encuentra
un reproductor o botón primario compatible. Los accesos a cuenta, perfiles,
compras y DRM siguen en manos del proveedor. También funciona desde el formulario
del mando y `/media/link/?key=...`. Ver [docs/media-links.md](docs/media-links.md).

Los enlaces web que no pertenezcan a las apps reconocidas se abren en Navegador
en Jarq, conservando todos sus parámetros y reutilizando su ventana. Esto funciona
con Win+Alt+Y y con el formulario del mando. El receptor valida destinos públicos
y no fuerza Play en las páginas genéricas.

## Pantalla ligera

El mando añade Pantalla para ver una imagen y tocar donde hacer clic. Al entrar
se activa Auto cada 2 s; se puede desmarcar para actualizar manualmente. Volver al
mando detiene la actualización. Conserva los permisos existentes y no abre otro
puerto. Ver [docs/screen-control.md](docs/screen-control.md).

Dentro de Pantalla, la rueda sobre la imagen también se envía a Jarq. Shift+rueda
desplaza horizontalmente; fuera de esta vista la rueda funciona normalmente en el
navegador del mando. Salir cancela las capturas y los movimientos pendientes.

La [pantalla en directo y el bloqueo de ventanas adicionales](docs/live-screen-and-popups.md) permiten controlar Jarq desde el mando con una imagen continua y conservar una sola página por webapp.

El botón «Última app» del mando y el botón de flechas opuestas de la barra táctil
vuelven a la última aplicación usada que siga abierta. Pulsarlo de nuevo alterna
entre ambas; desde Inicio recupera la más reciente. Omite aplicaciones cerradas y
queda deshabilitado si no hay otra disponible. El historial pertenece a la sesión
del agente y se reinicia al reiniciar ese servicio.
