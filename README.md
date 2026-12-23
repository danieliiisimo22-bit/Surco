<p align="center"><img src="web/surco.svg" alt="" width="68"></p>
<h1 align="center">Surco</h1>
<p align="center">Busca en YouTube Music y añade canciones o álbumes completos a la cola de descargas en MP3 o M4A.</p>
<p align="center"><strong><a href="../../releases/download/v1.1.1/Surco-1.1.1-windows-x64.zip">Descargar para Windows</a></strong> · <a href="../../releases/download/v1.1.1/Surco-1.1.1-android.apk">Descargar APK para Android</a> · <a href="#capturas">Capturas</a> · <a href="docs/uso.md">Guía de uso</a> · <a href="docs/compilar.md">Compilar</a></p>

![Pantalla inicial de Surco con el buscador vacío](docs/screenshots/inicio.webp)

## Empezar en tres pasos

1. Descarga el ZIP portable para **Windows 10 u 11 de 64 bits**. Python, Node.js y FFmpeg vienen en el paquete.
2. Haz clic derecho sobre el ZIP, elige **Extraer todo** y abre `surco.exe` en la carpeta extraída. La ventana de Surco usa Microsoft Edge o Google Chrome.
3. Busca un **artista**, un **álbum** o pega un **enlace de álbum de YouTube Music**. Marca las pistas que quieras o usa **Seleccionar álbum completo** y pulsa **Descargar selección**.

Pulsa **Inicio** o el logotipo de Surco para volver al buscador sin perder las canciones seleccionadas. En **Descargas** puedes ver el progreso, pausar o reintentar pistas y abrir la carpeta de los archivos guardados. **Ajustes** permite cambiar la carpeta y elegir el formato de audio.

En **Letras** puedes buscar una canción y comprobar si YouTube Music ofrece su letra. La **X** de la ventana cierra Surco y pausa la descarga activa.

## Android

El APK es compatible con **Android 10 o posterior** en dispositivos **ARM64 o x86-64**. Busca y selecciona canciones como en Windows. Encuentra el audio MP3 o M4A en **Música → Surco** y los informes en **Descargas → Surco**. Mantén abierta la app mientras descarga. Si Android cierra el proceso, pulsa **Continuar** en **Descargas** al volver. El catálogo y las descargas de Android usan fuentes disponibles sin iniciar sesión.

## Capturas

### Explorar las publicaciones de un artista

Busca **Soda Stereo**, abre la ficha del artista y elige **Álbumes**. La ficha también tiene pestañas para canciones, sencillos y EP.

![Ficha de Soda Stereo en Surco con las portadas de sus álbumes](docs/screenshots/artista.webp)

### Elegir dos canciones de una edición

En **Nada Personal**, marcamos **Nada Personal** y **Cuando Pase El Temblor**. También puedes seleccionar todo el álbum o combinar pistas de publicaciones distintas.

![Álbum Nada Personal de Soda Stereo con dos canciones marcadas en una versión anterior de Surco](docs/screenshots/seleccion.webp)

## Archivos y formatos

| Opción | Para qué sirve |
| --- | --- |
| **MP3 · 320 kbps** | Convierte el audio a un formato compatible con muchos reproductores. |
| **M4A · audio AAC original** | Conserva el audio AAC que ofrece la fuente, cuando está disponible. |
| **Carpeta de música** | Guarda los archivos por artista, año y álbum. La ubicación inicial es `%USERPROFILE%\Music\Surco`. |

Las pistas conservan sus etiquetas, el orden de la edición, la portada y la letra cuando la fuente los ofrece. Para ver estados de descarga, instalación desde cero y soluciones a problemas habituales, consulta la [guía de uso](docs/uso.md).

## Código y compilación

| Carpeta | Tecnología | Qué hace |
| --- | --- | --- |
| [`src/`](src) | Rust · Axum · Tokio | Ejecutable de Windows, servidor local, cola y guardado de archivos. |
| [`web/`](web) | HTML · CSS · JavaScript | Interfaz del buscador, las descargas y los ajustes. |
| [`bridge/`](bridge) | Python · ytmusicapi · yt-dlp · Mutagen | Consulta del catálogo, obtención del audio y escritura de etiquetas. |
| [`tests/`](tests) | Rust · Python · JavaScript · PowerShell | Pruebas de selección, catálogo, audio y arranque portable. |

Node.js ejecuta el JavaScript que utiliza yt-dlp para resolver desafíos de YouTube. FFmpeg prepara y verifica el audio.

Para generar el ZIP desde el código, abre PowerShell en la carpeta de `Cargo.toml` y ejecuta el script con los [requisitos de compilación](docs/compilar.md) instalados.

```powershell
powershell -ExecutionPolicy Bypass -File .\Empaquetar.ps1
```

El script compila el `.exe`, incluye las dependencias y prueba el ZIP antes de guardarlo en `dist/`.

Para compilar Android, usa Linux con JDK 17, Python 3.13, Gradle 8.13, Android SDK 36, NDK r28c, CMake y Ninja. Ejecuta `bash android/build-native.sh` con `ANDROID_NDK_HOME` apuntando al NDK y luego `gradle -p android assembleRelease`. El flujo de GitHub Actions compila y ejecuta pruebas en un emulador. El APK de distribución se firma con `apksigner`.

## Licencias

La licencia del código propio de Surco está por definir. Los componentes incluidos se distribuyen con sus licencias. Entre las principales están **MIT** para Node.js, Glasswork y ytmusicapi, **PSF v2** para Python, **GPLv3** para la compilación incluida de FFmpeg, **GPL-2.0-or-later** para Mutagen y **Unlicense** para yt-dlp. El ZIP contiene sus avisos y textos de licencia. [Licencias, versiones y fuentes de los componentes](docs/componentes.md)

El APK usa Chaquopy (MIT), una compilación de FFmpeg bajo LGPL, LAME (LGPL) y QuickJS-NG (MIT). Los textos de licencia nativos están en `assets/licencias/` dentro del APK. La publicación de Android incluye las fuentes nativas y el script de compilación.
