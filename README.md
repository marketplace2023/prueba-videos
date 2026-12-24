# Prueba de videos · Expediente Anime

| Carpeta | Formato | Contenido |
|---|---|---|
| [hinokami-del-manga-al-anime](hinokami-del-manga-al-anime) | Del manga al anime | Kimetsu no Yaiba, cap. 40 ↔ ep. 19. Video vertical 1080×1920 de 50 s, portada, JSON del episodio, viñetas, planos y voz. |

## Formatos

| Carpeta | Uso |
|---|---|
| [formatos/del-manga-al-anime](formatos/del-manga-al-anime) | Skill y motor (Python, Pillow, NumPy, FFmpeg). Lee su `SKILL.md`. |

Para volver a generar el episodio de Hinokami desde la raíz del repositorio:

```bash
python -m pip install -r formatos/del-manga-al-anime/requirements.txt
python formatos/del-manga-al-anime/render.py --episode hinokami-del-manga-al-anime/episodio.json --output video.mp4 --cover portada.png
```

Las fuentes y los créditos de cada episodio están en su `Fuentes.md`.
