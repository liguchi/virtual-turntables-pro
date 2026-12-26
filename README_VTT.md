# Virtual Turntables Pro (wxVTT)

**Virtual Turntables Pro** es un software de DJ profesional para PC desarrollado en Python con **wxPython**, inspirado en el legendario software pionero **Virtual Turntables (VTT)** creado por **Carrot Innovations** a finales de los años 90.

Esta versión integra potentes capacidades para **transmitir tus sesiones de DJ en vivo por radio en streaming** y utilizar **micrófono en directo con atenuación automática (Auto-Ducking / Talkover)**, convirtiendo el programa en una auténtica estación de radio y cabina de DJ profesional.

---

## 🎧 Características Principales

### 1. Transmisión de Radio en Streaming (Live Broadcasting)
- **Servidor HTTP Local Integrado**:
  - Transmite el audio de tu sesión directamente por la red local (LAN) o internet sin necesidad de configurar servidores externos.
  - Los oyentes solo tienen que abrir el enlace en cualquier navegador (Chrome, Edge, Firefox, Safari), reproductor multimedia (VLC, Winamp, AIMP) o teléfono móvil.
  - Contador de oyentes conectados en tiempo real y tiempo de transmisión al aire.
  - Botón **🔗 Copiar URL** para compartir el enlace al instante.
- **Cliente Fuente Icecast 2 / Shoutcast**:
  - Conexión a servidores de streaming remotos mediante el protocolo estándar `SOURCE`.
  - Soporte de punto de montaje (`/live.mp3`), contraseña de emisión y metadatos de emisión.
  - Actualización automática del título de la pista que está sonando (*ICY Metadata*).
- **Codificación MP3 en Tiempo Real**:
  - Utiliza el motor LAME (`lameenc`) para comprimir el flujo en directo con calidad profesional (64 a 320 kbps).

### 2. Micrófono en Vivo y Atenuación Automática (Auto-Ducking / Talkover)
- **Control de Micrófono Profesional**:
  - Botón iluminado **🎤 MIC ON AIR** (rojo brillante al aire, oscuro al silenciar).
  - Modo **Push-to-Talk (TALK / PTT)**: Mantén pulsada la tecla `T` o el botón con el ratón para hablar puntualmente.
  - Vúmetro LED independiente para vigilar el nivel de entrada de la voz y evitar saturación.
  - Control de ganancia y volumen de entrada del micrófono.
- **Auto-Ducking / Talkover Inteligente**:
  - Al hablar por el micrófono, la música de los platos se atenúa suavemente de forma automática (a -6 dB, -10 dB, -16 dB o silencio configurable).
  - Al dejar de hablar o silenciar el micrófono, la música vuelve fluidamente a su volumen original con transición suave (*attack* y *release*).
- **Monitoreo Configurable**:
  - Opción de escuchar o no la propia voz por los auriculares para evitar acoples (feedback) cuando se usan altavoces.

### 3. Doble Plato Giradiscos Virtual (Dual Decks)
- **Vinilos interactivos a 33 ⅓ RPM**: Renderizado vectorial anti-aliasing con surcos concéntricos, brillos dinámicos, puntos estroboscópicos estilo *Technics SL-1200*, brazo fonocaptor/aguja reactivo y etiquetas centrales que giran al ritmo de la música.
- **Scratching interactivo con ratón**: Haz clic sobre el vinilo y arrastra hacia adelante o atrás para realizar *scratching* analógico bidireccional en tiempo real con inercia realista.
- **Visualizador de Forma de Onda (Waveform)**: Dibuja los picos de la canción completa, posición del cabezal, puntos CUE y regiones de bucle con salto instantáneo (*seek*).

### 4. Control de Pitch, Nudge y Beatmatching
- **Fader de Pitch vertical**: Rango de velocidad y tempo de $\pm 16\%$ con centrado acústico en 0.0%.
- **Pitch Bend**: Botones `[+]` y `[-]` (y rueda del ratón) para acelerar o frenar momentáneamente el plato y cuadrar los golpes del compás.
- **Detector automático de BPM**: Análisis rítmico mediante transitorios y autocorrelación de energía.
- **Tap Tempo**: Botón `TAP` para marcar o corregir los BPM manualmente.
- **Botón SYNC**: Ajusta automáticamente el pitch del plato para igualar el tempo del otro plato al instante.

### 5. Mesa de Mezclas Central (DJ Mixer)
- **Canales A y B**:
  - Control de Ganancia (*Trim Gain*, -12 dB a +12 dB).
  - **Ecualizador de 3 bandas** (Agudos/High, Medios/Mid, Graves/Low) de -24 dB a +6 dB.
  - **Botones KILL**: Corte instantáneo de frecuencias para transiciones creativas.
  - Botón **PFL CUE** (Pre-escucha en auriculares).
  - Faders de volumen de canal de recorrido suave.
  - **Vúmetros estéreo de LEDs**: Medidores de nivel pico (Verde, Ámbar y Rojo de saturación).
- **Master & Monitor**:
  - Fader de volumen Master con limitador analógico suave (*soft-clip*).
  - Vúmetro estéreo Master.
  - Selector de curva de Crossfader: **Smooth** (potencia constante para House/Techno), **Linear** y **Cut** (corte rápido para hip-hop y scratch).
- **Crossfader horizontal**: Mezclador central fluido entre Plato A y Plato B.

### 6. Bucles (Looping) y Puntos Cue
- Botón clásico **CUE** (define el punto de inicio en pausa o salta y reproduce mientras se mantiene presionado).
- **Hot Cues (1, 2, 3)**: Puntos de salto rápido guardables por canción.
- **Loop In / Loop Out / Reloop**: Creación de bucles manuales o automáticos (1, 4 y 8 pulsos musicales).

### 7. Ruteo Multicanal de Audio
- Compatible con interfaces multicanal como **SSL 2+**, Focusrite, etc.
- Cuando la tarjeta tiene 4 canales de salida, enruta automáticamente el **Master** a las salidas 1-2 y la **Pre-escucha de Auriculares (PFL)** a las salidas 3-4.

### 8. Explorador Musical y Pistas Demo
- Compatible con **WAV, MP3, FLAC, OGG y AIFF**.
- Generador automático de dos pistas demo a 128 BPM (*House Groove* y *Electro Funk Beat*) en `demo_tracks/` para poder mezclar y probar el software inmediatamente.

### 9. Accesibilidad Total
- 100% controlable desde el teclado.
- Anuncios verbales integrados para lectores de pantalla (**NVDA** vía DLL nativa y **SAPI** de Windows).

---

## ⌨️ Tabla de Atajos de Teclado

### Radio Streaming y Micrófono
| Tecla | Acción |
| :--- | :--- |
| **F9** | Iniciar / Detener transmisión de radio en vivo |
| **F4** | Activar / Silenciar micrófono (On Air / Mute) |
| **T** | Hablar por micrófono (Push-To-Talk) |
| **Ctrl + L** | Copiar enlace de streaming al portapapeles |
| **Ctrl + R** | Abrir configuración de radio y micrófono |

### Plato A (Izquierda)
| Tecla | Acción |
| :--- | :--- |
| **Barra Espaciadora** | Reproducir / Pausar Plato A |
| **Q** | Fijar o saltar al punto CUE |
| **A** | Detener (Stop) |
| **W** | Empujar plato / Pitch Bend (+) |
| **S** | Frenar plato / Pitch Bend (-) |
| **F7** | Sincronizar BPM con Plato B (Sync) |

### Plato B (Derecha)
| Tecla | Acción |
| :--- | :--- |
| **Enter** | Reproducir / Pausar Plato B |
| **P** | Fijar o saltar al punto CUE |
| **L** | Detener (Stop) |
| **O** | Empujar plato / Pitch Bend (+) |
| **K** | Frenar plato / Pitch Bend (-) |
| **F8** | Sincronizar BPM con Plato A (Sync) |

### Mesa de Mezclas y Crossfader
| Tecla | Acción |
| :--- | :--- |
| **Flecha Izquierda** | Desplazar Crossfader hacia Plato A |
| **Flecha Derecha** | Desplazar Crossfader hacia Plato B |
| **Flecha Abajo** o **C** | Centrar Crossfader (50% A / 50% B) |
| **Inicio (Home)** | Crossfader 100% en Plato A |
| **Fin (End)** | Crossfader 100% en Plato B |

### Accesibilidad
| Tecla | Acción |
| :--- | :--- |
| **F12** | Anunciar estado general de los platos |
| **F11** | Anunciar BPMs de ambos platos |
| **F10** | Anunciar posición del Crossfader |
| **F1** | Ventana de ayuda con todos los atajos |

---

## 🚀 Cómo Ejecutar

1. **Haciendo doble clic** en el archivo:
   ```bat
   ejecutar_vtt.bat
   ```

2. O mediante la consola:
   ```powershell
   python vtt_main.py
   ```
