# Public repository privacy policy

Публичный Git repository должен описывать продукт, а не машину, аккаунты, местоположение или историю разработчика.

## Не коммитить

- реальные имена, email, телефоны, адреса, номера заказов и account identifiers;
- реальные компании и сценарии, по которым можно восстановить личную ситуацию;
- country/locale defaults, destination allowlists, Caller ID и лимиты реального экземпляра;
- состояние аккаунта, balance, CDR, provider resource ids и созданные SIP usernames;
- API keys, passwords, tokens, private keys и secret-store exports;
- identity vault databases, person-profile exports, реальные profile/field IDs и закрытые backups;
- записи, транскрипты, voice references, embeddings, отчёты и runtime logs;
- абсолютные пути, hostname, username ОС и локальную сетевую топологию;
- названия других локальных проектов и ссылки на их каталоги.

## Публичные примеры

- Используются только явно синтетические имена: `Example Customer`, `Example Retailer`, `EXAMPLE-001`.
- Телефоны, locales, страны, суммы и лимиты задаются как нейтральные placeholders, а не как правдоподобные локальные значения.
- Test fixtures не копируются из реальных звонков, даже если персональные поля были удалены.

## Перед первым commit и release

1. Проверить tracked и untracked files на secrets и персональные маркеры.
2. Поискать absolute paths, E.164 numbers, email, country/locale defaults, provider ids и названия локальных проектов.
3. Проверить, что generated Asterisk configs, runtime data и `.local/` игнорируются Git.
4. Запустить secret scanner и ручно просмотреть staged diff.
5. Не добавлять секрет в Git даже на один commit: после публикации его следует считать скомпрометированным, даже после удаления из history.
