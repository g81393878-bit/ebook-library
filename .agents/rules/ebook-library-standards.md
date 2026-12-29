# eBook Library & Reader Standards

- **Reader-Facing Copy Only:** Never display developer/implementation text (e.g. `data/books.json`, `books/`, `กันก๊อปปี้เบา`, pagination limits) in `index.html`, book cards, or footers.
- **Cover Cards:** Avoid overlaying HTML title/subtitle text on cover images that already contain baked-in text. Every book should have a distinct cover image or clean gradient without clipped text.
- **Audio (TTS) Standard:** Do not rely on `window.speechSynthesis` alone (fails in Facebook's in-app browser). Use `gTTS` + `ffmpeg` (`atempo=1.2,volume=3.0,alimiter=limit=0.95`) with Thai pronunciation normalization (`PRONUNCIATION_MAP` in `add_book.py`), `preload="none"`, and no redundant visible player box on the cover.
- **No Fake Interactive UI in Static Images:** Banner/promo images must never include fake search boxes or non-functional buttons.
- **Catalog Sync:** When adding a book, update `data/books.json`, `sitemap.xml`, and `FALLBACK_BOOKS` in `index.html` (with cache-busting on `fetch`).
- **Markdown Sanitization (Tables & Escapes):** Always convert Markdown tables (`| ... |` and `| :---- |`) to clean HTML `<table>` elements, unescape Google Docs Markdown escapes (`\$`, `\+`, `\.`, `\>`, etc.), and strip pipe/separator symbols before passing text to TTS.
