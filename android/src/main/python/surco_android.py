"""Android API and persistent download queue for the shared Surco interface."""

import copy
import json
import math
import re
import shutil
import subprocess
import threading
import unicodedata
import uuid
from collections import OrderedDict
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from yt_dlp import YoutubeDL

import catalog

MUSIC = "Music/Surco"
REPORTS = "Download/Surco"
ACTIVE = {"queued", "running", "paused"}
IN_PROGRESS = {"checking", "downloading", "converting", "tagging"}
FORMATS = {"mp3": "audio/mpeg", "m4a": "audio/mp4"}
OFFICIAL = "MUSIC_VIDEO_TYPE_ATV"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def safe_name(text):
    cleaned = "".join(
        "_" if character in '<>:"/\\|?*' or unicodedata.category(character) == "Cc" else character
        for character in text
    )
    return cleaned.encode()[:180].decode(errors="ignore").strip(" .") or "Sin nombre"


def comparable(text):
    return " ".join("".join(
        char if char.isalnum() else " " for char in unicodedata.normalize("NFKC", text).lower()
    ).split())


def duration_matches(expected, actual):
    return math.isfinite(actual) and actual > 0 and (expected <= 0 or abs(actual - expected) <= 3)


def ffmpeg(binary, args, stop=None):
    with subprocess.Popen([binary, "-hide_banner", "-loglevel", "error", "-nostdin", *args],
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
        for _ in range(300):
            try:
                _, stderr = process.communicate(timeout=1)
                require(process.returncode == 0, stderr.decode(errors="replace")[-1200:] or "Falló FFmpeg.")
                return
            except subprocess.TimeoutExpired:
                if stop and stop.is_set():
                    process.kill()
                    raise ValueError("Trabajo detenido.")
        process.kill()
        raise ValueError("Se agotó el tiempo para preparar el audio.")


class Queue:
    def __init__(self, root, libraries, storage):
        self.root = Path(root) / "surco"
        self.root.mkdir(parents=True, exist_ok=True)
        self.database = self.root / "queue.json"
        self.ffmpeg = str(Path(libraries) / "libsurco_ffmpeg.so")
        self.quickjs = str(Path(libraries) / "libsurco_qjs.so")
        self.storage = storage
        self.condition = threading.Condition()
        self.albums = OrderedDict()
        self.state = {"format": "m4a", "jobs": []}
        if self.database.is_file():
            self.state = json.loads(self.database.read_text(encoding="utf-8"))
        self.active = None
        for job in self.state["jobs"]:
            if job["status"] in {"queued", "running"}:
                job["status"] = "paused"
            for item in job["items"]:
                if item["status"] in IN_PROGRESS:
                    item.update(status="pending", detail="")
                self.recover(item)
        self.save()
        threading.Thread(target=self.dispatch, name="Surco-descargas", daemon=True).start()

    def save(self):
        provisional = self.database.with_suffix(".tmp")
        provisional.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        provisional.replace(self.database)

    def recover(self, item):
        if item.pop("publishing", False):
            if self.storage.isPublished(item["uri"]):
                item.update(status="saved", detail="Audio del álbum descargado y comprobado.")
            else:
                self.storage.discard(item.pop("uri"))
                item.pop("path", None)
                item.pop("lyrics", None)

    def config(self):
        return dict(directory=MUSIC, format=self.state["format"], browser="")

    def job(self, job_id):
        for job in self.state["jobs"]:
            if job["id"] == job_id:
                return job
        raise ValueError("No se encontró esta descarga.")

    def job_view(self, job):
        result = copy.deepcopy(job)
        for item in result["items"]:
            if item["status"] == "saved" and not self.storage.isPublished(item["uri"]):
                item.update(status="missing", detail="El archivo ya no está en la carpeta de música.")
            item.pop("uri", None)
            item.pop("publishing", None)
        if result["status"] == "completed" and any(item["status"] == "missing" for item in result["items"]):
            result["status"] = "attention"
        return result

    def enqueue(self, body):
        album = self.albums.get(body.get("album_id"))
        require(album, "Vuelve a abrir el álbum antes de descargar.")
        indices = body.get("tracks") or []
        require(isinstance(indices, list) and 0 < len(indices) <= len(album["tracks"])
                and all(type(index) is int and 1 <= index <= len(album["tracks"]) for index in indices),
                "Selecciona pistas válidas del álbum.")
        tracks = [album["tracks"][index - 1] for index in sorted(set(indices))]
        require(all(not track["unavailable"] for track in tracks), "La selección incluye una pista sin audio oficial.")
        config = self.config()
        for job in self.state["jobs"]:
            if (job["album"]["id"] == album["id"] and job["config"] == config
                    and tracks == [item["track"] for item in job["items"]]):
                if job["status"] not in ACTIVE:
                    job["status"] = "queued"
                    self.save()
                    self.condition.notify()
                return dict(id=job["id"], duplicate=True)
        job = dict(id=uuid.uuid4().hex, album=album, config=config, status="queued",
                   items=[dict(track=track, status="pending") for track in tracks])
        self.state["jobs"].append(job)
        self.save()
        self.condition.notify()
        return dict(id=job["id"], duplicate=False)

    def control(self, job, action):
        if action in {"pause", "cancel"}:
            require(job["status"] in ACTIVE, "Este trabajo ya terminó.")
            job["status"] = "paused" if action == "pause" else "cancelled"
            if self.active and self.active[0] == job["id"]:
                self.active[1].set()
            for item in job["items"]:
                if item["status"] in IN_PROGRESS:
                    item.update(status="pending", detail="")
        else:
            require(job["status"] not in {"queued", "running"}, "El trabajo ya está en curso.")
            job["status"] = "queued"
            self.condition.notify()
        self.save()
        return {"ok": True}

    def api(self, path, body):
        parsed = urlsplit(path)
        route = unquote(parsed.path)
        search = {"/search": "search", "/lyrics/search": "search_lyrics"}
        if body is None and route in search:
            query = parse_qs(parsed.query).get("q", [""])[0].strip()
            require(0 < len(query) <= 500, "Escribe un artista, álbum o canción.")
            return catalog.main(dict(op=search[route], q=query))
        entry = re.fullmatch(r"/(albums|artists|lyrics)/([A-Za-z0-9_-]{1,180})", route)
        if body is None and entry:
            section, identifier = entry.groups()
            data = catalog.main(dict(op={"albums": "album", "artists": "artist", "lyrics": "lyrics"}[section],
                                     id=identifier))
            if section == "albums":
                with self.condition:
                    self.albums[data["id"]] = data
                    self.albums.move_to_end(data["id"])
                    if len(self.albums) > 50:
                        self.albums.popitem(last=False)
            return data

        with self.condition:
            if route == "/bootstrap" and body is None:
                return dict(config=self.config(), ready=all(Path(path).is_file() for path in (self.ffmpeg, self.quickjs)))
            if route == "/jobs" and body is None:
                ordered = sorted(reversed(self.state["jobs"]), key=lambda job: job["status"] not in ACTIVE)
                return [self.job_view(job) for job in ordered[:max(100, sum(job["status"] in ACTIVE for job in ordered))]]
            if route == "/settings" and isinstance(body, dict):
                require(body.get("format") in FORMATS, "Formato no válido.")
                self.state["format"] = body["format"]
                self.save()
                return {"ok": True}
            if route == "/download" and isinstance(body, dict):
                return self.enqueue(body)
            control = re.fullmatch(r"/jobs/([a-f0-9]{32})/(pause|resume|cancel)", route)
            if control and isinstance(body, dict):
                return self.control(self.job(control[1]), control[2])
            if route == "/folder" and isinstance(body, dict):
                folder = MUSIC
                if body.get("job_id"):
                    job = self.job_view(self.job(body["job_id"]))
                    saved = next((item for item in job["items"] if item["status"] == "saved"), None)
                    require(saved, "Este trabajo todavía no tiene archivos guardados.")
                    folder = saved["path"].rsplit("/", 1)[0]
                return dict(path=folder)
            report = re.fullmatch(r"/report/([a-f0-9]{32})", route)
            if report and isinstance(body, dict):
                job = self.job_view(self.job(report[1]))
            else:
                raise ValueError("Operación no reconocida.")
        return self.report(job)

    def report(self, job):
        title = job["album"]["title"]
        labels = {"saved": "Guardada", "missing": "Archivo no localizado", "error": "No guardada"}
        rows = []
        for item in job["items"]:
            cells = (item["track"]["number"], item["track"]["title"], labels.get(item["status"], "Pendiente"),
                     item.get("detail", ""), item.get("lyrics", ""), item.get("path", ""))
            rows.append("<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in cells) + "</tr>")
        text = (f'<!doctype html><html lang="es"><meta charset="utf-8"><title>Surco</title><h1>{escape(title)}</h1>'
                f'<p>{escape(job["album"]["artist"])}</p><table><thead><tr><th>Pista</th><th>Canción</th><th>Estado</th>'
                '<th>Resultado</th><th>Letra</th><th>Archivo</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></html>")
        file = self.root / f"report-{uuid.uuid4().hex}.html"
        file.write_text(text, encoding="utf-8")
        try:
            uri = str(self.storage.stage(REPORTS, f"Surco-{safe_name(title)}.html", "text/html"))
            try:
                self.storage.write(uri, str(file))
                name = str(self.storage.fileName(uri))
                self.storage.publish(uri)
            except Exception:
                self.storage.discard(uri)
                raise
        finally:
            file.unlink(missing_ok=True)
        return dict(path=f"{REPORTS}/{name}")

    def dispatch(self):
        while True:
            with self.condition:
                job = next((job for job in self.state["jobs"] if job["status"] == "queued"), None)
                if job is None:
                    self.condition.wait()
                    continue
                stop = threading.Event()
                self.active = job["id"], stop
                job["status"] = "running"
                self.save()
            try:
                self.run_job(job, stop)
            finally:
                with self.condition:
                    self.active = None

    def run_job(self, job, stop):
        album = job["album"]
        root = self.root / job["id"]
        root.mkdir(exist_ok=True)
        cover = root / "cover.jpg"
        try:
            pending = [item for item in job["items"] if item["status"] != "saved"
                       or not self.storage.isPublished(item.get("uri", ""))]
            if pending and not stop.is_set():
                fresh = catalog.main(dict(op="album", id=album["id"]))
                require(fresh["playlist_id"] == album["playlist_id"] and comparable(fresh["title"]) == comparable(album["title"]),
                        "La publicación cambió desde la selección. Vuelve a abrir el álbum.")
                if album["image"] and not cover.is_file():
                    try:
                        response = catalog.cover_response(album["image"])
                        response.raise_for_status()
                        raw = root / "cover.download"
                        raw.write_bytes(response.content)
                        self.storage.jpeg(str(raw), str(cover))
                    except Exception:
                        cover.unlink(missing_ok=True)
            for item in pending:
                if stop.is_set():
                    return
                track = item["track"]
                try:
                    self.update(item, stop, "checking", "Comprobando la pista de esta edición…")
                    current = fresh["tracks"][track["number"] - 1:track["number"]]
                    require(current and not current[0]["unavailable"] and current[0]["video_id"] == track["video_id"]
                            and comparable(current[0]["title"]) == comparable(track["title"]),
                            "Cambió una pista de la publicación. Vuelve a abrir el álbum.")
                    self.download(job, item, root, cover, stop)
                except Exception as error:
                    with self.condition:
                        if item.get("publishing"):
                            self.recover(item)
                        if not stop.is_set():
                            if item["status"] != "saved":
                                item.update(status="error", detail=str(error)[-1500:])
                        self.save()
        except Exception as error:
            with self.condition:
                if not stop.is_set():
                    for item in job["items"]:
                        if item["status"] != "saved":
                            item.update(status="error", detail=str(error)[-1500:])
        finally:
            with self.condition:
                if not stop.is_set():
                    done = all(item["status"] == "saved" and self.storage.isPublished(item["uri"]) for item in job["items"])
                    job["status"] = "completed" if done else "attention"
                    self.save()
                    if done:
                        shutil.rmtree(root, ignore_errors=True)

    def update(self, item, stop, status, detail):
        with self.condition:
            require(not stop.is_set(), "Trabajo detenido.")
            item.update(status=status, detail=detail)
            self.save()

    def download(self, job, item, root, cover, stop):
        album, track, fmt = job["album"], item["track"], job["config"]["format"]
        source = catalog.main(dict(op="source", id=track["video_id"]))
        require(source["video_id"] == track["video_id"] and source["source_type"] == OFFICIAL
                and comparable(source["title"]) == comparable(track["title"])
                and comparable(source["artist"]) == comparable(track["artist"])
                and (not source["duration"] or duration_matches(track["duration"], source["duration"])),
                "La fuente no coincide con el audio oficial de esta edición.")
        stage = root / str(track["number"])
        stage.mkdir(exist_ok=True)
        prepared = stage / f"prepared.{fmt}"

        def on_progress(_):
            require(not stop.is_set(), "Trabajo detenido.")

        self.update(item, stop, "downloading", "Descargando el audio de la lista del álbum…")
        with YoutubeDL({
            "quiet": True, "noprogress": True, "no_warnings": True, "noplaylist": True,
            "socket_timeout": 25, "retries": 2, "fragment_retries": 2, "cachedir": False,
            "fixup": "never", "outtmpl": str(stage / "source.%(ext)s"),
            "format": "bestaudio[ext=m4a]" if fmt == "m4a" else "bestaudio",
            "js_runtimes": {"quickjs": {"path": self.quickjs}}, "progress_hooks": [on_progress],
        }) as downloader:
            info = downloader.extract_info(f'https://music.youtube.com/watch?v={track["video_id"]}', download=True)
            audio = Path(downloader.prepare_filename(info))
        require(audio.is_file() and audio.resolve().parent == stage.resolve(), "El motor no guardó el archivo previsto.")
        self.update(item, stop, "converting", "Preparando el audio…")
        codec = ["-c:a", "libmp3lame", "-b:a", "320k"] if fmt == "mp3" else ["-c:a", "copy"]
        ffmpeg(self.ffmpeg, ["-y", "-i", audio, "-map", "0:a:0", "-vn", "-map_metadata", "-1", *codec, prepared], stop)
        self.update(item, stop, "tagging", "Incorporando los datos del álbum, portada y letra disponible…")
        tags = catalog.tag(dict(path=str(prepared), cover=str(cover), album=album, track=track,
                                lyrics=source["lyrics"], lyrics_status=source["lyrics_status"]))
        require(duration_matches(track["duration"] or source["duration"], tags["duration"]),
                "La duración del archivo no coincide con la pista del álbum.")
        ffmpeg(self.ffmpeg, ["-xerror", "-i", prepared, "-map", "0:a:0", "-f", "null", "-"], stop)
        folder = f'{MUSIC}/{safe_name(album["artist"])}/{safe_name(album["year"] + " - " + album["title"])}'
        filename = f'{track["number"]:02d} - {safe_name(track["title"])}.{fmt}'
        with self.condition:
            require(not stop.is_set(), "Trabajo detenido.")
            uri = str(self.storage.stage(folder, filename, FORMATS[fmt]))
            item.update(uri=uri, publishing=True, lyrics=tags["lyrics"], path=f"{folder}/{filename}")
            self.save()
        self.storage.write(uri, str(prepared))
        with self.condition:
            if stop.is_set():
                self.recover(item)
                self.save()
                return
            item["path"] = f"{folder}/{self.storage.fileName(uri)}"
            self.save()
            self.storage.publish(uri)
            item.pop("publishing")
            item.update(status="saved", detail="Audio del álbum descargado y comprobado.")
            self.save()
        shutil.rmtree(stage, ignore_errors=True)


_queue = None
_startup = threading.Lock()


def request(raw, root, libraries, storage):
    global _queue
    message = json.loads(raw)
    reply = {"id": message["id"]}
    try:
        with _startup:
            if _queue is None:
                _queue = Queue(root, libraries, storage)
        reply["data"] = _queue.api(message["path"], message.get("body"))
        if message["path"] == "/folder":
            reply["openFolder"] = reply["data"]["path"]
    except Exception as error:
        reply["error"] = str(error)[-1500:] or "No se pudo completar la operación."
    return json.dumps(reply, ensure_ascii=False)
