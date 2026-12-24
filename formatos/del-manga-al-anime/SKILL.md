---
name: del-manga-al-anime
description: Enfrenta la viñeta del manga y el plano del anime que la adapta, escena por escena. Produce un episodio vertical narrado de Expediente Anime (1080×1920) con portada, para TikTok o Reels.
---

# Expediente Anime · Del manga al anime

Cada episodio defiende **una tesis comparativa** que se entiende en una frase: qué añadió, quitó o cambió el anime respecto al manga en un momento concreto. Comprueba el capítulo y el episodio exactos. Distingue lo que se ve en las páginas o en pantalla de la lectura editorial. El gancho abre una pregunta y la última escena la responde.

## Identidad del formato

- **Regleta manga ↔ anime.** Bajo la cabecera aparecen el capítulo a la izquierda y el episodio a la derecha. Unos pilotos rojos marcan qué lado está en pantalla. Entre ambos, el contador de comparación (02 / 05).
- **Viñetas entintadas.** El motor imprime cada viñeta con la misma tinta y el mismo papel. Así todo el manga se ve igual, aunque venga de escaneos distintos.
- **Corte de tinta.** Las escenas cambian con un tajo diagonal negro de filo rojo y un golpe grave.
- **Frase protagonista.** Una frase a pantalla completa que oscurece la imagen. La segunda línea va en cursiva roja.
- **Subtítulos** con barra roja. Las `*palabras*` entre asteriscos se pintan en rojo.
- **Portada.** La viñeta y el plano partidos en diagonal, con título grande y pregunta.

### Composiciones (`layout`)

| layout | Qué muestra | Úsalo para |
|---|---|---|
| `split` | Viñeta arriba y plano abajo, separados por un corte diagonal | Gancho: el mismo momento, dos versiones |
| `wipe` | Viñeta a pantalla completa; una cortina roja destapa el plano en `wipe_at` | Diferencias que se ven de golpe: color, movimiento, escenario |
| `manga` | Página impresa sobre trama; el plano entra como tarjeta «EN EL ANIME» en `reveal_at` | Cuando el argumento está en el papel: texto, onomatopeya, composición |
| `anime` | Plano a sangre; la viñeta entra como recorte «EN EL MANGA» en `reveal_at` | Cuando el argumento está en pantalla: luz, animación, sonido |
| `recap` | Archivo de pruebas: cada pareja del episodio, viñeta = plano | Cierre y veredicto, normalmente con frase protagonista |

Orden por defecto si no indicas `layout`: `split`, luego `wipe`, `manga` y `anime` en rotación, y `recap` al final. Usa entre 3 y 6 escenas. Lo ideal son 5: el gancho, tres diferencias y el veredicto.

## Conversación y entregas

1. **Tema y duración.** Si falta el tema, pregunta qué anime y qué escena quiere comparar. Si solo hay anime, propón dos o tres escenas con diferencias visibles entre manga y anime. Duración entre 30 segundos y 3 minutos; por defecto, 45–55 s.
2. **Investigación y guion.** Verifica capítulo, episodio y hechos. Entrega:
   - **Guion para la voz**: un bloque que contenga solo lo que se pronuncia, con una línea en blanco entre escenas, listo para ElevenLabs.
   - **Plan de montaje**: por escena, el `layout`, el kicker y el título, la viñeta (capítulo y página) y el plano (episodio y minuto aproximado) que necesitas, los subtítulos y, si procede, la frase protagonista.
   - **Portada**: título de una o dos palabras, pregunta de dos líneas y la pareja de imágenes.
   - **Fuentes**.
3. **Voz y materiales.** Pide **un único MP3** con la voz terminada. Para cada escena, pide una viñeta y un plano, en ese orden. Si falta alguna imagen, dilo en el plan y propón otra composición; no inventes imágenes.
4. **Montaje.** Con la voz y las imágenes, ajusta los `start`, los `caption_starts`, y también `reveal_at` / `wipe_at`, al audio real: la revelación debe caer justo cuando la voz nombra la diferencia. Ejecuta el motor si el entorno lo permite. Revisa un fotograma por escena (`--frames`) antes de entregar.

## Producción

Requiere Python 3, Pillow, NumPy y FFmpeg. Las fuentes (OFL) van incluidas en `fuentes/`. Desde esta carpeta:

```bash
python -m pip install -r requirements.txt
python render.py --episode episodio.json --output video.mp4 --cover portada.png
python render.py --episode episodio.json --output prueba.mp4 --preview --frames control/
```

`--preview` genera un MP4 de 360×640 para revisar. `--frames` guarda un JPG de control por escena.

### JSON del episodio

Todas las rutas se resuelven desde la carpeta del JSON.

Raíz:
- `series`: nombre del anime para la cabecera.
- `chapter` / `episode`: aparecen en la regleta, por ejemplo `"Cap. 40"` y `"Ep. 19"`.
- `voice`: MP3 o WAV con la locución completa. Cada escena lleva `start` (en segundos; la primera, 0). `tail` es el colchón final, 0.6 s por defecto.
- `cover`: `manga`, `anime`, `manga_crop` y `anime_crop` (`{focus, zoom}`), `title`, `question` (las líneas se separan con `\n`; una línea que empieza por `*` va en cursiva roja) y `tag`.

Escena:
- `title`, `kicker` y `layout`.
- `images`: `[viñeta, plano]`, siempre en ese orden.
- `crops`: `[{focus:[x,y], zoom}, {focus:[x,y], zoom}]`, uno por imagen. `focus` va de 0 a 1 y marca qué parte de la imagen se conserva al recortar. Preserva caras, manos, objetos y onomatopeyas que sostienen la comparación.
- `manga_label` / `anime_label` (opcional): sustituyen la etiqueta por defecto, por ejemplo `"Manga · Cap. 40, pág. 12"`.
- `reveal_at` (`manga`, `anime`) y `wipe_at` (`wipe`): el segundo local de la escena en que aparece la otra versión. Por defecto, la mitad de la escena.
- `pairs` (`recap`, opcional): índices de las escenas cuyas parejas se muestran. Por defecto, las demás escenas, hasta 4.
- `captions`: frases cortas con `*acento*`. `caption_starts` da sus inicios en segundos locales, empezando en 0.
- `statement` (opcional): `{text, accent, caption}`. Aparece con el subtítulo número `caption` (empieza en 0). En lugar de `caption` puedes usar `at` con un segundo local.
- `drift` (opcional, `anime`): desplazamiento lento del encuadre.

También existe un modo de prueba sin locución única: cada escena lleva su propio `voice` o `duration`.

Si no hay herramientas de ejecución, entrega el guion, el plan, el JSON completo y la lista exacta de archivos que debe aportar el usuario. No presentes un MP4 como renderizado sin haberlo reproducido.

## Demo

`demo/` contiene el anillo de Frieren (cap. 30 / ep. 14) con narración sintética por escenas. Consulta los [créditos](demo/Fuentes.md) antes de reutilizar el material.
