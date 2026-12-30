![Voxel Forge Model Splitter](assets/banner.png)

# Voxel Forge Model Splitter

[English](README.md) · **Español** · [Instalación](INSTALL.es.md) · [v0.1.1](CHANGELOG.md) · [Voxel Forge](https://voxelforge.org/)

Convierte un conjunto en color, una superficie pintada o un sólido sin color en piezas imprimibles. Comprueba las juntas, los encastres y cada orientación en un visor local.

**[Descargar Model Splitter · v0.1.1 ZIP](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/download/v0.1.1/voxel-forge-model-splitter-v0.1.1.zip)** · [Notas de versión](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/tag/v0.1.1) · [Todas las skills](https://github.com/VoxelForge3D/voxel-forge-3d-printing-skills/blob/main/README.es.md)

## Qué puedes crear

Un faro de tres colores con seis sólidos imprimibles y cinco uniones con encastres. El ejemplo incluye el 3MF original y genera los STL orientados, assembly.3mf, ASSEMBLY.txt y revision.json.

![Resultado del ejemplo incluido](assets/example.png)

Una región pintada puede carecer de espesor. Las regiones planas compatibles se convierten en insertos con alojamiento. Las superficies curvas, las texturas, los degradados y algunos modificadores requieren revisión o modelado. Un encastre de alineación puede requerir retención o adhesivo.

[Descargar el ejemplo 3D interactivo](https://github.com/VoxelForge3D/voxel-forge-model-splitter/releases/download/v0.1.1/Lighthouse.html) · Abre el HTML localmente. Arrastra para girar y usa el deslizador para ver el montaje.

## Instalación en Windows

El ejemplo usa las dependencias de Python instaladas. Para juntas curvas complejas puede hacer falta un programa de modelado. El visor HTML funciona sin conexión.

1. Instala [Codex](https://developers.openai.com/codex/quickstart/) o [Antigravity](https://antigravity.google/download) y [uv](https://docs.astral.sh/uv/getting-started/installation/) o Python 3.10 o superior con pip. La [guía completa](INSTALL.es.md) incluye enlaces y configuración.
2. Descomprime el ZIP de la skill fuera de las carpetas del asistente. Abre PowerShell donde está `SKILL.md`. La primera descarga de dependencias necesita conexión.
3. Elige **un** comando según el asistente que uses.

```powershell
.\install.cmd codex
.\install.cmd antigravity
.\install.cmd both
```

El instalador prepara un entorno de Python aislado para cada skill y lo comparte entre ambos asistentes. Los programas CAD y los laminadores se instalan aparte. Reinicia el asistente o abre una sesión nueva después de instalar.

## Prueba el ejemplo

```powershell
.\run.cmd doctor
.\run.cmd demo demo
.\run.cmd viewer demo --out assembly.html
.\run.cmd coupon --out coupon
```

Ejecuta estos comandos desde la carpeta descomprimida de la skill. Busca `Dependencies OK`. La prueba crea una carpeta nueva. Para repetirla, usa otro nombre de salida.

## Pídeselo a tu asistente

En Codex, comienza el mensaje con `$voxel-forge-model-splitter`. En Antigravity, menciona la skill por su nombre. Adjunta los archivos de referencia.

> Separa este 3MF por colores para imprimir cada parte con un solo material. Oculta las juntas, añade encastres de alineación donde sea viable y muéstrame el montaje y una probeta.

## Antes de imprimir

Ejecuta `.\run.cmd profiles` y adapta una copia de un perfil JSON a tu volumen de impresión, márgenes, boquilla, ancho de línea, material y holgura. Revisa la orientación frente a la carga real. Inspecciona las capas y comprueba físicamente los ajustes críticos.

El laminado automático admite perfiles locales compatibles de Anycubic Slicer Next. Se detectan OrcaSlicer, PrusaSlicer, Bambu Studio y Cura para usarlos manualmente. Fusion MCP es opcional. Las herramientas nunca envían trabajos a imprimir.

Para probar la instalación de forma aislada, ejecuta `python tests/smoke.py --demo`. El [flujo técnico en inglés](references/workflow.md) detalla comandos, métodos de medición y límites.

---

Software e instrucciones · [MIT](LICENSE) · [Identidad visual](BRAND.md) · [Voxel Forge](https://voxelforge.org/) · Santa Cruz de la Sierra, Bolivia
