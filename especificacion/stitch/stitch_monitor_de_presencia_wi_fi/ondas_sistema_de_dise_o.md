---
name: "Ondas — Sistema de Diseño"
description: "Sistema sobrio, claro y tranquilo para una aplicación doméstica de detección de movimiento por señal Wi-Fi, sin cámaras, con soporte completo de modo claro y oscuro."
---

## Overview

**Ondas** es un sistema de diseño para una aplicación doméstica que detecta movimiento en las habitaciones mediante variaciones en la señal Wi-Fi, sin cámaras ni lenguaje visual de alarma o vigilancia. La personalidad del sistema es **serena, doméstica, legible y técnica sin estridencias**: transmite la calma de un instrumento de hogar bien calibrado.

El estilo combina **minimalismo tonal** con **contornos orgánicos suaves**: superficies de papel cálido en modo claro y neutros profundos sin negro puro en modo oscuro, jerarquía tipográfica nítida y estados siempre acompañados de icono y texto.

## Colors

La paleta parte de un cobalto sereno y apagado como color primario para estados activos y controles principales, acompañado de un bronce cálido secundario para estados de calibración, acentos de umbral y avisos técnicos discretos. En ningún caso se utilizan rojos estridentes ni verdes neón propios de alarmas.

- **Primary:** Cobalto apagado (`#103566` en claro, `#AAC7FF` en oscuro) para acciones principales, navegación activa y el estado **Movimiento** sin connotación de alerta.
- **Secondary:** Bronce cálido (`#805524` en claro, `#F5BB81` en oscuro) para el estado **Calibrando**, la línea de umbral en Laboratorio y avisos discretos.
- **Surfaces:** Escala tonal limpia (`surface` → `surface-container-low` → `surface-container` → `surface-container-high`) que separa tarjetas y secciones mediante contraste suave antes que con bordes pesados.
- **Error:** Reservado exclusivamente para fallos reales del sistema, nunca para indicar movimiento.

```yaml
colors:
  light:
    primary: "#103566"
    on-primary: "#FFFFFF"
    primary-container: "#D6E3FF"
    on-primary-container: "#073060"
    secondary: "#805524"
    on-secondary: "#FFFFFF"
    secondary-container: "#FFEEE0"
    on-secondary-container: "#492900"
    tertiary: "#4B3000"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#FFEEDB"
    on-tertiary-container: "#442B00"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#FAF9FE"
    on-background: "#1A1B1F"
    surface: "#FAF9FE"
    surface-dim: "#DAD9DE"
    surface-bright: "#FAF9FE"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F4F3F8"
    surface-container: "#EEEDF2"
    surface-container-high: "#E8E7EC"
    surface-container-highest: "#E3E2E7"
    on-surface: "#1A1B1F"
    surface-variant: "#E0E2ED"
    on-surface-variant: "#43474F"
    outline: "#747780"
    outline-variant: "#C4C6D0"
    inverse-surface: "#2F3034"
    inverse-on-surface: "#F1F0F5"
    inverse-primary: "#AAC7FF"
  dark:
    primary: "#AAC7FF"
    on-primary: "#073060"
    primary-container: "#2C4C7E"
    on-primary-container: "#ECF0FF"
    secondary: "#F5BB81"
    on-secondary: "#492900"
    secondary-container: "#653E0E"
    on-secondary-container: "#FFEEE0"
    tertiary: "#F2BE71"
    on-tertiary: "#442B00"
    tertiary-container: "#694500"
    on-tertiary-container: "#FFEEDB"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#121317"
    on-background: "#E3E2E7"
    surface: "#121317"
    surface-dim: "#121317"
    surface-bright: "#38393D"
    surface-container-lowest: "#0D0E11"
    surface-container-low: "#1A1B1F"
    surface-container: "#1E2023"
    surface-container-high: "#292A2E"
    surface-container-highest: "#333538"
    on-surface: "#E3E2E7"
    surface-variant: "#43474F"
    on-surface-variant: "#C4C6D0"
    outline: "#8D909A"
    outline-variant: "#43474F"
    inverse-surface: "#E3E2E7"
    inverse-on-surface: "#2F3034"
    inverse-primary: "#405F92"
```

## Typography

Se emplean tres familias de Google Fonts seleccionadas por su equilibrio entre calma doméstica y precisión técnica: **Archivo** para titulares, **Plus Jakarta Sans** para cuerpo y controles, y **Spline Sans Mono** para lecturas numéricas, marcas temporales y parámetros de Laboratorio.

Todo valor numérico, duración o umbral utiliza `tabular-nums` para evitar saltos visuales en actualizaciones en tiempo real.

```yaml
typography:
  display-lg:
    fontFamily: "Archivo"
    fontSize: 36px
    fontWeight: 600
    lineHeight: 42px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Archivo"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Archivo"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Archivo"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.15px
  title-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  title-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.3px
  mono-md:
    fontFamily: "Spline Sans Mono"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

El sistema sigue una retícula fluida de **2 columnas en móvil** (`390px`) para las tarjetas compactas de habitación con barra inferior fija de navegación, y una **cascada lineal centrada** (ancho máximo `1120px`) en ordenador (`1280px`) para Laboratorio, donde una barra superior de controles precede a las cuatro etapas secuenciales de lectura y análisis.

La escala de espaciado parte de una unidad base de `4px`, manteniendo separados los márgenes internos de tarjeta (`16px`) de los huecos entre secciones (`24px`–`32px`).

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 24px
  section: 32px
  page-margin: 16px
```

## Elevation & Depth

La profundidad se resuelve mediante **capas tonales** y **contornos sutiles de 1px** (`outline-variant` al 40–60% o sólido suave), sin sombras pesadas ni desenfoques de vidrio (`backdrop-blur`). En modo claro las tarjetas se apoyan en `surface-container-lowest` sobre `surface`; en modo oscuro se apoyan en `surface-container-low` sobre `surface`.

## Shapes

Contornos orgánicos suaves: las tarjetas principales usan `16px` (`lg`), los controles e inputs `12px` (`md`), los elementos internos `8px` (`DEFAULT`), y las insignias de estado o avisos discretos usan píldora completa (`full`).

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

El movimiento es sereno y funcional: transiciones breves de color y opacidad en cambios de estado, pausa o cambio de tema claro/oscuro. Nada parpadea de forma continua ni simula una sirena o radar.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 160ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tono:** Sobrio, claro, cercano y descriptivo. Nunca alarmista ni policial.
- **Terminología estricta:** Los cuatro estados de habitación son exclusivamente **"Movimiento"**, **"Sin movimiento"**, **"Calibrando"** y **"Sin datos"**. Queda terminantemente prohibido usar la palabra **"vacía"** o sinónimos de alarma ("alerta", "intruso", "vigilancia").
- **Accesibilidad de estado:** Todo estado se comunica siempre con **icono + texto**, nunca únicamente mediante color.
- **Formatos temporales:** Se expresan de forma natural y concisa en español: `"desde hace 2 min"`, `"desde hace 1 h"`, `"desde hace 18 s"`.
- **Mayúsculas:** Tipo frase (*Sentence case*) en títulos, botones, etiquetas y navegación.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Select** → `@components/select.html` — `select-native`, `select-custom`
