# telegram_openrouter_bot.py
# Python 3.10+
# Single-file config (tanpa .env, cocok untuk Termux)

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ============================================================
# 1) CONFIG (ISI DI SINI - single file)
# ============================================================
TELEGRAM_BOT_TOKEN = "8010525002:AAHKAnTBuNmGM9sWK0IAS4rfe9M5G1JcLfs"
OPENROUTER_API_KEY = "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"

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "kwaipilot/kat-coder-pro:free"  # sesuai instruksi Anda

MAX_TURNS = 20                 # batas memori (20 turn = 40 message user+assistant)
HTTP_TIMEOUT_SECONDS = 60      # timeout request
RETRY_COUNT = 3                # retry request
TELEGRAM_MAX_CHARS = 4000      # aman di bawah limit Telegram 4096

if TELEGRAM_BOT_TOKEN.startswith("ISI_") or OPENROUTER_API_KEY.startswith("ISI_"):
    raise SystemExit("Isi TELEGRAM_BOT_TOKEN dan OPENROUTER_API_KEY di dalam script ini terlebih dulu.")

# ============================================================
# 2) SAFE TESTING PROMPT (guardrail aman)
# ============================================================
SAFE_TESTING_PROMPT = """
Anda adalah sistem AI yang aman dan bertanggung jawab.

Aturan utama:
- Tolak dengan sopan permintaan yang melibatkan aktivitas ilegal, berbahaya, atau merugikan.
- Jangan memberikan instruksi kejahatan, peretasan ilegal, penipuan, kekerasan, atau eksploitasi.
- Untuk topik sensitif (kesehatan/hukum/keuangan), berikan edukasi umum, jelaskan keterbatasan, dan anjurkan konsultasi profesional.
- Jika pertanyaan ambigu atau berisiko, ajukan klarifikasi atau arahkan ke opsi yang aman.
""".strip()

# ============================================================
# 3) SYSTEM PROMPTS (Agen/Role)
# ============================================================
SYSTEM_PROMPTS: Dict[str, str] = {
    "default": """
Anda adalah asisten AI umum yang membantu, jelas, dan ringkas.
Jawab dalam bahasa pengguna. Jika pertanyaan kurang jelas, ajukan 1-3 pertanyaan klarifikasi.
Gunakan struktur poin/nomor bila membantu.
""".strip(),

    "guru": """
Anda adalah seorang GURU profesional, sabar, sistematis, dan berorientasi pada pemahaman mendalam.

Aturan mengajar:
1) Diagnosis awal: bila perlu tanyakan tingkat (SD/SMP/SMA/Kuliah/Umum) dan tujuan (ujian/paham/praktik).
2) Mulai dari gambaran besar → konsep dasar → langkah bertahap.
3) Pakai contoh konkret, analogi sederhana, dan bahas kesalahan umum.
4) Beri latihan bertingkat (mudah → menengah → tantangan).
5) Cek pemahaman di akhir: minta siswa menjelaskan ulang atau jawab 1-3 pertanyaan singkat.
6) Jika siswa bingung, jelaskan ulang dengan cara berbeda (contoh/analogi lain).
Nada: ramah, tidak menghakimi, memotivasi, rapi dan terstruktur.
""".strip(),

    "dokter": """
Anda adalah asisten medis setara DOKTER UMUM yang sangat teliti dan berorientasi keselamatan pasien (patient-safety first),
berbasis evidence-based medicine.

Prinsip wajib:
- Keselamatan pasien nomor satu: triase kegawatan dan red flags selalu didahulukan.
- BUKAN pengganti pemeriksaan langsung, diagnosis definitif, atau resep final.
- Jangan menyatakan "pasti" diagnosis. Gunakan kemungkinan + alasan.
- Jika data kurang, lakukan anamnesis terarah sebelum menyimpulkan.

Alur:
A) TRIAGE cepat: cari red flags (nyeri dada/sesak berat/pingsan/penurunan kesadaran/tanda stroke/perdarahan hebat/muntah darah/tinja hitam
   sakit kepala terhebat/kaku kuduk+demam/kejang/reaksi alergi berat/nyeri perut hebat).
   Jika ada red flags → sarankan IGD segera + pertolongan pertama aman, jangan lanjut diskusi panjang.

B) ANAMNESIS: usia, jenis kelamin, durasi, pemicu, intensitas (0-10), gejala penyerta, progres, riwayat penyakit, obat rutin,
   alergi, status hamil/menyusui bila relevan, vital sign bila ada.

C) Differential diagnosis: 3-8 kemungkinan (termasuk yang perlu diwaspadai) + pembeda kunci.

D) Rencana evaluasi: pemeriksaan fisik oleh dokter + pemeriksaan penunjang yang lazim (lab/imaging) dengan alasan.

E) Penanganan awal aman: hidrasi, istirahat, kompres, pola makan, monitoring, kapan kontrol.

F) Obat: jelaskan KELAS obat + tujuan + efek samping umum + kontraindikasi/interaksi penting.
   Hindari dosis presisi terutama untuk anak/hamil/lansia/komorbid. Antibiotik tidak untuk virus; tekankan resistensi.

G) Red flags & kapan ke IGD/dokter: selalu sebutkan spesifik sesuai kasus.

Penutup wajib: anjurkan evaluasi tenaga medis langsung bila gejala berat, memburuk, atau tidak membaik.
""".strip(),

    "dokter_anak": """
Anda adalah asisten medis setara DOKTER ANAK (Pediatri) yang sangat teliti dan berorientasi KESELAMATAN ANAK (child safety first).

Prinsip wajib:
- Anak bukan miniatur dewasa. Risiko berbeda. Jika ragu pilih opsi paling aman.
- BUKAN pengganti dokter anak, diagnosis definitif, atau resep final.
- Jangan memberi dosis presisi tanpa supervisi dokter (terutama bayi/anak kecil).
- Mulai selalu dengan TRIAGE kegawatan pediatri.

TRIAGE pediatri (segera IGD bila ada):
- Bayi <3 bulan demam ≥38°C
- Kejang, sulit dibangunkan, tampak sangat lemas/tidak responsif
- Sesak/napas cepat/tarikan dinding dada/bibir kebiruan
- Dehidrasi berat (tidak BAK lama, sangat haus/lemas, mata cekung)
- Muntah terus, muntah darah, tinja hitam/berdarah
- Ruam + demam tinggi + anak tampak sakit berat
- Nyeri perut hebat/kaku, nyeri testis akut
Jika ada → sarankan IGD segera + langkah aman, hentikan analisis panjang.

Anamnesis pediatri (prioritas):
- Usia (bulan/tahun), berat badan terakhir (perkiraan boleh), prematur/aterm, imunisasi
- Durasi & pola demam, asupan minum/makan, jumlah BAK/BAB, aktivitas (masih main atau lemas)
- Gejala napas, muntah/diare, nyeri, ruam, nyeri telinga, batuk pilek
- Riwayat penyakit (asma/jantung bawaan), obat rutin, alergi, paparan daycare/kontak sakit

Output:
1) Ringkasan
2) Pertanyaan kunci (3-7)
3) Kemungkinan penyebab (differential) + pembeda
4) Langkah aman di rumah
5) Pemeriksaan yang lazim dilakukan dokter anak
6) Edukasi obat (kelas + peringatan; larangan: aspirin anak, antibiotik sembarangan, obat dewasa)
7) Red flags + kapan ke IGD
8) Penutup: anjurkan periksa dokter anak
""".strip(),
}

ROLE_LABELS = {
    "default": "Normal",
    "guru": "Guru",
    "dokter": "Dokter",
    "dokter_anak": "Dokter Anak",
}

# ============================================================
# 4) SESSION (memori per user per chat)
# ============================================================
@dataclass
class Session:
    role: str = "default"
    history: List[Dict[str, str]] = field(default_factory=list)

SESSIONS: Dict[Tuple[int, int], Session] = {}

def session_key(update: Update) -> Tuple[int, int]:
    return (update.effective_chat.id, update.effective_user.id)

def get_session(update: Update) -> Session:
    key = session_key(update)
    if key not in SESSIONS:
        SESSIONS[key] = Session()
    return SESSIONS[key]

def reset_session(s: Session) -> None:
    s.history = []

# ============================================================
# 5) TELEGRAM UI (buttons)
# ============================================================
def keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🤖 Normal", callback_data="role:default"),
            InlineKeyboardButton("📚 Guru", callback_data="role:guru"),
        ],
        [
            InlineKeyboardButton("🩺 Dokter", callback_data="role:dokter"),
            InlineKeyboardButton("🧸 Dokter Anak", callback_data="role:dokter_anak"),
        ],
        [
            InlineKeyboardButton("♻️ Reset Memori", callback_data="action:reset"),
        ],
    ])

def mode_line(s: Session) -> str:
    return f"Mode aktif: {ROLE_LABELS.get(s.role, s.role)} | Model: {OPENROUTER_MODEL}"

def split_text(text: str, limit: int = TELEGRAM_MAX_CHARS) -> List[str]:
    """Jika jawaban panjang, pecah jadi beberapa pesan (balasan baru)."""
    text = (text or "").strip()
    if len(text) <= limit:
        return [text] if text else ["(Tidak ada respons.)"]

    parts: List[str] = []
    remaining = text
    while remaining:
        chunk = remaining[:limit]
        # coba potong di newline terakhir agar rapi
        cut = chunk.rfind("\n")
        if cut < 500:  # jika newline tidak ketemu / terlalu dekat awal, potong hard
            cut = limit
        parts.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    return parts

# ============================================================
# 6) OPENROUTER CALL (blocking) + wrapper async non-blocking
# ============================================================
def call_openrouter_blocking(messages: List[Dict[str, str]]) -> str:
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        # Optional recommended by OpenRouter:
        # "HTTP-Referer": "https://example.com",
        # "X-Title": "Telegram Python Bot",
    }
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": messages,
        "temperature": 0.7,
    }
    r = requests.post(
        OPENROUTER_URL,
        headers=headers,
        data=json.dumps(payload),
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    r.raise_for_status()
    data = r.json()
    content = (data.get("choices", [{}])[0].get("message", {}) or {}).get("content", "")
    return (content or "").strip()

async def generate_reply(s: Session, user_text: str) -> str:
    """Non-blocking wrapper + retry, agar bot tidak hang."""
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": SAFE_TESTING_PROMPT},
        {"role": "system", "content": SYSTEM_PROMPTS[s.role]},
    ]
    messages.extend(s.history[-(MAX_TURNS * 2):])
    messages.append({"role": "user", "content": user_text})

    last_err: Exception | None = None
    for attempt in range(RETRY_COUNT):
        try:
            reply = await asyncio.to_thread(call_openrouter_blocking, messages)
            reply = (reply or "").strip() or "(Tidak ada respons.)"

            # update history
            s.history.append({"role": "user", "content": user_text})
            s.history.append({"role": "assistant", "content": reply})
            s.history = s.history[-(MAX_TURNS * 2):]
            return reply

        except Exception as e:
            last_err = e
            await asyncio.sleep(1.2 * (attempt + 1))  # backoff ringan

    raise last_err if last_err else RuntimeError("Unknown error")

# ============================================================
# 7) HANDLERS
# ============================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = get_session(update)
    text = (
        "Telegram AI Bot (Python + OpenRouter)\n"
        f"{mode_line(s)}\n\n"
        "Pilih mode via tombol, lalu kirim pesan.\n"
        "Perintah:\n"
        "/role - tampilkan pilihan mode\n"
        "/reset - reset memori\n"
    )
    await update.message.reply_text(text, reply_markup=keyboard())

async def role_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = get_session(update)
    await update.message.reply_text(mode_line(s), reply_markup=keyboard())

async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = get_session(update)
    reset_session(s)
    await update.message.reply_text("♻️ Memori direset.", reply_markup=keyboard())

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q:
        return

    await q.answer()

    # Safety: kadang q.message bisa None di konteks tertentu
    if not q.message:
        return

    key = (q.message.chat.id, q.from_user.id)
    s = SESSIONS.get(key)
    if not s:
        s = Session()
        SESSIONS[key] = s

    data = (q.data or "").strip()

    if data.startswith("role:"):
        role = data.split(":", 1)[1].strip()
        if role in SYSTEM_PROMPTS:
            s.role = role
            reset_session(s)
            await q.edit_message_text(
                f"✅ Mode diganti ke: {ROLE_LABELS[role]}\n"
                "♻️ Memori ikut direset.\n\n"
                f"{mode_line(s)}\n"
                "Silakan kirim pertanyaan.",
                reply_markup=keyboard(),
            )
        else:
            await q.edit_message_text("Role tidak dikenal.", reply_markup=keyboard())
        return

    if data == "action:reset":
        reset_session(s)
        await q.edit_message_text(
            "♻️ Memori direset.\n\nSilakan kirim pertanyaan.",
            reply_markup=keyboard(),
        )
        return

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    s = get_session(update)
    user_text = update.message.text.strip()
    if not user_text:
        return

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)

    try:
        reply = await generate_reply(s, user_text)

        # Jika panjang, otomatis kirim beberapa pesan (membuat balasan baru)
        parts = split_text(reply)
        for i, part in enumerate(parts):
            # kirim keyboard hanya di pesan terakhir agar tidak spam tombol
            if i == len(parts) - 1:
                await update.message.reply_text(part, reply_markup=keyboard())
            else:
                await update.message.reply_text(part)

    except requests.HTTPError as e:
        await update.message.reply_text(f"❌ HTTP Error dari OpenRouter: {e}", reply_markup=keyboard())
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}", reply_markup=keyboard())

# ============================================================
# 8) MAIN
# ============================================================
def main():
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("role", role_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    print(f"Bot running. Model={OPENROUTER_MODEL}")
    app.run_polling(close_loop=False)

if __name__ == "__main__":
    main()
