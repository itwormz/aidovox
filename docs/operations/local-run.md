# Локальный прогон (локальные модели STT/TTS)

Этот сценарий запускает приложение и локальные модели на **машине оператора**
(Mac с Apple Silicon или машину с NVIDIA). На CPU синтез может быть медленным.

> **Важно (репозиторий).** Все данные и настройки пишутся только в **git-ignored**
> каталог (по умолчанию `.local/instance`). Никогда не коммитьте `data/`, `secrets/`,
> `artifacts/`, `models/`, `*.log`, `*.sqlite3`. Скрипты это проверяют через
> `git check-ignore` и отказываются писать внутрь рабочего дерева вне игнорируемых
> путей.

## 1. Зависимости

Приложение:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e .
```

Модели — по платформе.

**NVIDIA (faster-whisper + OmniVoice):**

```bash
pip install "faster-whisper" "omnivoice"
# torch под вашу CUDA, например:
pip install torch==2.8.0+cu128 torchaudio==2.8.0+cu128 --extra-index-url https://download.pytorch.org/whl/cu128
```

**Apple Silicon (mlx-whisper + OmniVoice):**

```bash
pip install "mlx-whisper" "omnivoice"
pip install torch==2.8.0 torchaudio==2.8.0
```

Модели скачиваются при первом использовании:
`large-v3-turbo` (STT), `mlx-community/whisper-large-v3-turbo` (STT, Mac),
`k2-fsa/OmniVoice` (TTS, 0.6B, zero-shot клонирование).

## 2. Данные и секреты

Используйте игнорируемый каталог (пример — `.local/instance`):

```bash
export AIDOVOX_DATA_DIR="$PWD/.local/instance"
```

Проверка, что путь не попадёт в git:

```bash
git check-ignore -v "$AIDOVOX_DATA_DIR"   # должен совпасть .local/
```

## 3. Настройка профилей

Сначала запустите приложение по [README](../../README.ru.md) и создайте первую
учётную запись в том же каталоге данных. Настройте профиль LLM для диалога.

Скрипт пишет и активирует STT/TTS профили и, при `--use-voice-profile`, берёт
референс из активного voice-профиля (для клонирования голоса):

```bash
# NVIDIA, с образцом из активного голосового профиля
python scripts/voice/local_voice_setup.py \
  --data-dir "$AIDOVOX_DATA_DIR" \
  --stt-adapter faster_whisper --stt-model large-v3-turbo \
  --tts-adapter omnivoice --tts-model k2-fsa/OmniVoice \
  --use-voice-profile

# Apple Silicon, со своим WAV и текстом записи в соседнем .txt
python scripts/voice/local_voice_setup.py \
  --data-dir "$AIDOVOX_DATA_DIR" \
  --stt-adapter mlx_whisper --stt-model mlx-community/whisper-large-v3-turbo \
  --reference /path/to/reference.wav
```

То же можно задать в UI «Модели»: `source_kind=local_worker`, `adapter`, `model_id`,
а для TTS — `voice=<путь к референс-WAV>`. При выборе `--use-voice-profile`
скрипт сохраняет копию образца в
`$AIDOVOX_DATA_DIR/artifacts/voice-clone/reference.wav` (+ `.txt`).

## 4. Проверка без телефона

End-to-end через AudioSocket (реальные локальные модели, без PSTN):

```bash
python scripts/voice/audio_runtime_smoke.py \
  --data-dir "$AIDOVOX_DATA_DIR" \
  --question "Hello, can you hear me?"
```

Скрипт печатает распознанный текст ответа агента. Для оценки тембра
прослушайте синтез в разделе «Голоса» приложения. Предобученные веса
[OmniVoice](https://github.com/k2-fsa/OmniVoice/issues/211) лицензируются под CC BY-NC.

## 5. Запуск приложения

```bash
python scripts/voice/audio_runtime.py --data-dir "$AIDOVOX_DATA_DIR" --task path/to/task.yaml
# или всё приложение с runtime:
AIDOVOX_DATA_DIR="$AIDOVOX_DATA_DIR" AIDOVOX_RUNTIME_ENABLED=1 \
  uvicorn aidovox.app:create_app --factory --port 8000
```

## 6. Ограничения

- `mlx_whisper` работает только на Apple Silicon; на NVIDIA используйте `faster_whisper`.
- `omnivoice` требует `torch`; на CPU медленно, предпочтителен GPU/Apple Silicon.
- Секреты и артефакты — только в игнорируемых путях, никогда в репозитории.
