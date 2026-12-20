# OpenRouter integration

OpenRouter — внешний OpenAI-совместимый provider, который закрывает LLM, STT и TTS
одним ключом и позволяет проверять real voice pipeline без загрузки локальных моделей.
Это профиль `external_endpoint`; `local_worker`/`local_endpoint` остаются
вариантами для локального запуска.

## 1. Endpoints

- LLM: `POST /api/v1/chat/completions` (OpenAI chat completions).
- STT: `POST /api/v1/audio/transcriptions`.
  - JSON: `{"model": "...", "input_audio": {"data": "<base64>", "format": "wav"}}`.
  - Либо multipart `file` + `model` (OpenAI SDK совместимо), лимит 25 MB.
  - Ответ: `{"text": "...", "usage": {...}}`.
- TTS: `POST /api/v1/audio/speech`.
  - Тело: `{"model": "...", "input": "...", "voice": "...", "response_format": "pcm"|"mp3"}`.
  - Ответ: raw audio byte stream, не JSON; заголовок `X-Generation-Id`.
  - `pcm` предпочтителен для realtime, `mp3` — для хранения.

Model discovery без ключа:

```sh
curl "https://openrouter.ai/api/v1/models?output_modalities=transcription"
curl "https://openrouter.ai/api/v1/models?output_modalities=speech"
```

## 2. Credential

- API key хранится только в закрытом app-managed secret storage (`0600`, вне SQLite,
  вне Git): `secret_dir/openrouter-api-key`.
- **Provisioning/management key не умеет inference**: `/key` и `/keys` работают, но
  `/chat/completions` отвечает `401 User not found`. Если выдан такой ключ, из него
  создаётся обычный inference-ключ:
  `python scripts/openrouter/openrouter_provision_key.py --name aidovox --limit 5`
  (idempotent: удаляет одноимённый ключ и создаёт заново). Секрет сохраняется как
  `secret_dir/openrouter-inference-key` и не печатается.
- В product UI ключ вводится в Models → LLM/STT/TTS profile → `external_endpoint` →
  password-поле; после сохранения API возвращает только `credential_configured`.
- Ключ не выводится, не логируется, не попадает в export/diagnostics.
- Base URL для профиля: `https://openrouter.ai/api/v1`.

Локальная проверка без звонков и без скачивания моделей:

```sh
uv run python scripts/openrouter/provider_check.py
uv run python scripts/openrouter/openrouter_live_check.py
```

`provider_check.py` вызывает только `GET /models`; `openrouter_live_check.py` делает
минимальные реальные вызовы, которые могут тарифицироваться (0.4 с тишины для STT, одно слово для TTS, один токен для
LLM) и печатает только capability/health/latency. Значения ключей не выводятся.

## 3. Маппинг на адаптеры

| Компонент | Adapter | Model ID (пример) |
|---|---|---|
| STT | `openai_compatible` (audio transcriptions) | `openai/whisper-large-v3` |
| LLM | `openai_compatible` (chat completions) | по выбору в Models |
| TTS | `openai_compatible` (audio speech) | `openai/gpt-4o-mini-tts-*` или иной speech-модель |

Для проверки клонирования голоса используйте [локальный прогон](../operations/local-run.md).

## 4. Ограничения и безопасность

- Remote LLM получает STT transcript, включая слова собеседника. Проверьте предупреждение о передаче данных внешней модели перед запуском.
- TTS тарифицируется по символам, STT — по секундам/токенам, LLM — по токенам.
  Стенд должен учитывать стоимость; реальные звонки не запускаются автоматически.
- Один upstream-запрос ограничен ~60 секундами; длинные фрагменты делить.
- OpenRouter — внешний сервис: это `external_endpoint`, а не локальный worker.
  Отсутствие сети/ключа должно давать безопасный health-код, а не «AI unavailable».
- Проверка ключа и моделей не является разрешением на реальные звонки или PSTN.
