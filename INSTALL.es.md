# Instalación y configuración de la impresora

[English](INSTALL.md) · [Catálogo](https://github.com/VoxelForge3D/voxel-forge-3d-printing-skills/blob/main/README.es.md) · [Voxel Forge](https://voxelforge.org/)

## 1. Elige las aplicaciones

Instala [Codex](https://developers.openai.com/codex/quickstart/) o [Google Antigravity](https://antigravity.google/download) e inicia sesión. Puedes usar ambos. Probamos los paquetes en Windows. El instalador de Python también admite rutas personalizadas para otros entornos. Para descargar los ZIP públicos puedes prescindir de Git y de una cuenta de GitHub.

| Tarea | Programa | Preparación |
|---|---|---|
| Ejemplo de Mechanical Design | [FreeCAD](https://www.freecad.org/download/) | Instala la versión de escritorio. Su intérprete de Python debe poder importar FreeCAD. La versión probada incluye `bin/python.exe`. |
| Ejemplo de Organic Modeling o vistas renderizadas | [Blender](https://www.blender.org/download/) | Instala una versión actual de escritorio con soporte STL. Ábrela una vez para completar la configuración. |
| Separar un STL o 3MF | Las dependencias que instala Model Splitter | Puedes probar el faro sin CAD, laminador ni impresora. El visor funciona en el navegador sin conexión. |
| Proyectos nativos de Fusion | [Autodesk Fusion](https://www.autodesk.com/products/fusion-360/overview) | Opcional. Usa una cuenta adecuada al trabajo y una conexión MCP local autorizada. |
| Estimar tiempo y material | [Anycubic Slicer Next](https://www.anycubic.com/slicerNextDownload) | Opcional. Ábrelo y configura la impresora, la boquilla, el material y el proceso. |

## 2. Prepara Python

Elige una de las dos opciones.

- **Recomendada en Windows**. Instala [uv](https://docs.astral.sh/uv/getting-started/installation/) con el siguiente comando. Vuelve a abrir PowerShell y comprueba `uv --version`. Omite la instalación si ya lo tienes.
- **Alternativa**. Instala [Python para Windows](https://www.python.org/downloads/windows/) 3.10 o superior con pip. Comprueba `py -3 --version` y `py -3 -m pip --version`. Si falta `py`, utiliza `python`. Las versiones 3.11 a 3.13 pueden crear el entorno directamente. Con otras versiones compatibles, el instalador puede descargar uv temporalmente mediante pip.

```powershell
winget install --id astral-sh.uv -e
```

## 3. Descarga e instala

- **[Model Splitter](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/download/v0.1.1/voxel-forge-model-splitter-v0.1.1.zip)** · [v0.1.1](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/tag/v0.1.1)

1. Descarga la skill. Para comprobar el archivo puedes ejecutar `Get-FileHash -Algorithm SHA256 .\PAQUETE.zip` con su nombre real. Compara la suma con la publicada en GitHub.
2. Descomprime el ZIP en una carpeta con permiso de escritura, por ejemplo `C:\VF`, fuera de las carpetas de skills de los asistentes. Abre PowerShell en la carpeta que contiene `SKILL.md` e `install.cmd`.
3. Revisa los scripts y ejecuta **uno** de los siguientes comandos. Repite el proceso solo para las demás skills que quieras. La primera descarga de dependencias necesita conexión.

```powershell
.\install.cmd codex
.\install.cmd antigravity
.\install.cmd both
```

Cada skill instala las versiones indicadas en `requirements.txt` en su propio entorno. Ambos clientes comparten ese entorno. Las aplicaciones de diseño, los perfiles de impresión y las credenciales se mantienen bajo tu control.

| Destino | Ruta predeterminada |
|---|---|
| Codex | `$CODEX_HOME/skills` si está definido. En otro caso, `~/.codex/skills` |
| Antigravity | `~/.gemini/config/skills` |
| Entorno en Windows | `%LOCALAPPDATA%/VoxelForge/skills/<nombre-de-la-skill>` |

El equivalente en Python es `python install.py --target both`. Añade `--dry-run` para verificar los destinos sin instalar. Usa `--codex-root` o `--antigravity-root` para indicar otras carpetas de skills. Si cambias la carpeta de entornos mediante `VOXEL_FORGE_HOME`, conserva el mismo valor en las sesiones posteriores. Si solo tienes uv, sustituye `python` por `uv run --no-project --python 3.13 python` en los comandos de Python.

## 4. Comprueba que funciona

```powershell
.\run.cmd doctor
.\run.cmd demo demo
.\run.cmd profiles
```

Busca `Dependencies OK`. Los programas opcionales ausentes se indican por separado. El ejemplo crea una carpeta nueva llamada `demo`. Usa otro nombre si repites la prueba. Mechanical Design genera una bieleta en FCStd, STEP y STL. Organic Modeling genera una calabaza en BLEND y STL. Model Splitter genera seis STL y un montaje. Para verlo ejecuta `.\run.cmd viewer demo --out montaje.html` y abre el HTML.

Abre una conversación nueva en tu asistente. Si hace falta, reinicia la aplicación. Pide la skill por el nombre indicado en su README. Usa otra carpeta para tus proyectos.

## 5. Configura tu impresora

Copia `profiles/standard-04.json` a tu proyecto como `mi-impresora.json`. Edita la copia. Indica el volumen rectangular de impresión, el margen de cada borde XY, la boquilla, el ancho de línea, la altura de capa, el material y la holgura por lado. Usa mm y punto decimal. Para una máquina de 220 × 220 × 250 mm con 5 mm de margen, la comprobación usa 210 × 210 × 250 mm. Para una cama redonda elige un rectángulo interior. Verifica pinzas y zonas excluidas en el laminador.

```powershell
.\run.cmd profiles --profile .\mi-impresora.json
.\run.cmd fit .\pieza.stl --profile .\mi-impresora.json --pose 0 0 0 --pose 90 0 0 --load 1 0 0 --out posturas
```

Sustituye las rutas por las tuyas. `--load` indica la dirección de la carga en los ejes del modelo. Compara tamaño, superficie de apoyo, caras inferiores y alineación de la carga con la normal a las capas. La resistencia y el ajuste se comprueban físicamente. Una holgura de 0,20 mm por lado añade 0,40 mm al diámetro de un orificio circular. Imprime una probeta con el material y la postura finales.

## 6. Laminado y Fusion opcionales

Para Anycubic Slicer Next, sustituye los tres nombres del segundo comando por perfiles locales compatibles tomados del primero. Utiliza archivos STL de un solo material. Revisa `comparison.json`, el indicador `review_required` y la vista previa. Comprueba primera capa, soportes y zonas excluidas, sobre todo si el registro indica `calc_exclude_triangles`. El programa no envía trabajos a imprimir. Mantén privados el G-code y los registros.

```powershell
.\run.cmd profiles --anycubic
.\run.cmd slice .\pieza.stl --presets "IMPRESORA" "PROCESO" "FILAMENTO" --out prueba
```

Con OrcaSlicer, PrusaSlicer, Bambu Studio o Cura, importa el STL orientado, selecciona tu impresora y filamento, revisa las capas y registra las estimaciones manualmente.

Para Fusion, sigue las [instrucciones de Autodesk](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Claude-MCP-connector-failing-to-connect-to-Autodesk-Fusion.html). Si quieres utilizar la conexión local, habilita el servidor MCP en Preferencias y usa el puerto que figura allí. Si indica 27182, ejecuta `.\run.cmd fusion --port 27182` para consultar su estado. La utilidad se conecta localmente. Esta comprobación funciona sin configurar otro servidor en el asistente.

## Solución de problemas y actualizaciones

- **Falta una herramienta**. Revisa `.\run.cmd doctor --json` en tu equipo. Indica la ruta real con una variable de PowerShell, por ejemplo `$env:VF_BLENDER = 'D:\Apps\Blender\blender.exe'`. También se admiten `VF_FREECAD`, `VF_FREECAD_PYTHON`, `VF_FUSION`, `VF_ANYCUBIC`, `VF_ANYCUBIC_DATA`, `VF_ORCA`, `VF_PRUSA`, `VF_BAMBU` y `VF_CURA`. La variable de datos apunta a la carpeta de perfiles. Las demás apuntan a ejecutables.
- **Faltan paquetes compatibles**. Prueba uv con Python 3.13 en un equipo compatible. Verifica la conexión. El instalador solicita paquetes binarios y mantiene intacto el Python del programa CAD.
- **No aparece la skill**. Comprueba el cliente y la ruta. La carpeta de la skill debe contener directamente `SKILL.md`. Reinicia el cliente.
- **Actualizar**. Descomprime la nueva versión por separado. Ejecuta el instalador con el mismo destino. Se detendrá ante carpetas desconocidas o archivos modificados. Guarda los cambios antes de mover la carpeta en conflicto.
- **Quitar**. Mueve la carpeta de la skill fuera del directorio del asistente elegido. Cuando ningún asistente utilice esa skill, puedes eliminar únicamente su propio entorno.
- **Informar de un problema**. Abre un issue en el repositorio correspondiente. Incluye la versión, el sistema operativo y un ejemplo mínimo que puedas compartir. Retira las rutas personales, datos de cuenta, claves, registros y archivos de clientes.
