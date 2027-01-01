# Як відновити бази biomon з бекапу

Складено 01.01.2027. Команди сценаріїв 1, 2, 3 і 4 перевірено в тимчасовому кластері PostgreSQL 16,
повне відновлення всіх 9 баз теж. Переїзд на новий сервер (сценарій 5) цілком не репетирували.
Репозиторій публічний, тож адреси й шляхів сервера тут нема: `$BACKUPS` означає теку з бекапами.
Повна версія зі шляхами лежить у `instance/ВІДНОВЛЕННЯ_БАЗ.md` на комп'ютері адміністратора.

## Спершу: три правила

1. **Нічого не видаляти.** Зіпсовану базу перейменувати, а не стирати: у ній можуть бути зміни, яких нема в бекапі.
2. **Одразу сховати добрі копії.** Нічний запуск стирає старші дампи і на сервері, і у віддаленій копії. Тому перше, що робимо на сервері:
   ```bash
   BACKUPS=/шлях/до/бекапів
   mkdir -p $BACKUPS/manual/avariya_$(date +%Y%m%d)
   cp -p $BACKUPS/postgres/* $BACKUPS/manual/avariya_$(date +%Y%m%d)/
   ```
3. **Завжди `ON_ERROR_STOP=1`.** Дамп сам переходить у базу зі своєю назвою (`\connect ct_db`).
   Без цього параметра помилка «база вже існує» не зупинить команду, і рядки підуть у робочу базу.

## Де що лежить

| Що | Де |
|---|---|
| Дампи на сервері | `$BACKUPS/postgres/<база>_backup_<дата>_<час>.sql.gz` |
| Ролі й паролі баз | там само, `globals_roles_<дата>_<час>.sql.gz` |
| Ті самі файли поза сервером | віддалена копія (Google Drive) |
| Копії, зроблені вручну | `$BACKUPS/manual/` |
| GeoServer | `$BACKUPS/geoserver/` |

| База | Власник | Для чого |
|---|---|---|
| `biomon_project_db` | `biomon_user` | користувачі, ролі, установи, угоди, інструкції |
| `ct_db` | `ct_user` | фотопастки |
| `pam_db` | `pam_user` | акустика |
| `sdm_db` | `sdm_user` | моделі поширення |
| `geodata` | `geodata_editors` | геодані |

Власники решти баз: список `OWNER` у `restore_cluster.sh`. `pam_db` та бази інших сайтів читають користувачів
або установи з `biomon_project_db`, тож якщо впала вона, проблеми будуть на всіх сайтах. Після її відновлення зв'язок повертається сам.

**Чого в бекапі нема:** фото, аудіо, файлів `.env`, налаштувань PostgreSQL і nginx.

## Який сценарій мій

| Що сталося | Сценарій |
|---|---|
| Хочу лише подивитись, що в бекапі | 1 |
| Зіпсовано чи стерто одну таблицю або частину рядків | 1, потім 2 |
| База зіпсована або порожня, але існує | 3 |
| Бази нема зовсім | 4 |
| Сервера нема | 5 |
| Потренуватись на ноутбуці | 6 |

Усі команди нижче виконуються на сервері. Приклад для `biomon_project_db`;
для іншої бази змінити назву й власника за таблицею. Спочатку вибрати дамп, зроблений ДО аварії:

```bash
BACKUPS=/шлях/до/бекапів
ls -la $BACKUPS/postgres/
DB=biomon_project_db
OWNER=biomon_user
F=$BACKUPS/postgres/${DB}_backup_ДАТА_ЧАС.sql.gz

gzip -t "$F" && echo "архів цілий"
zcat "$F" | tail -5                                      # має бути "PostgreSQL database dump complete"
zcat "$F" | head -80 | grep -E '^CREATE DATABASE'        # є рядок = новий формат, нема = старий
```

Старий формат мають дампи до 01.01.2027 включно. Для нього в сценаріях 3 і 4 інша команда, вона вказана окремо.

## Сценарій 1. Розгорнути копію поруч із робочою базою

Робочу базу це не зачіпає. Годиться для обох форматів.

```bash
sudo -u postgres psql -X -d postgres -c "CREATE DATABASE restore_test TEMPLATE template0 OWNER $OWNER"

gunzip -c "$F" | sed -E '1,80{/^(CREATE|ALTER) DATABASE /d;/^\\connect /d}' \
  | sudo -u postgres psql -X -q -v ON_ERROR_STOP=1 -d restore_test > /dev/null && echo ГОТОВО

sudo -u postgres psql -d restore_test -c '\dt'
```

`sed` вирізає рядки з назвою бази, без нього дані пішли б у робочу. Коли копія більше не потрібна:

```bash
sudo -u postgres psql -X -d postgres -c "DROP DATABASE restore_test"
```

## Сценарій 2. Повернути одну таблицю

Спершу сценарій 1. Потім порівняти, скільки рядків у копії й у робочій базі:

```bash
T='public.user_roles'
for d in restore_test $DB; do sudo -u postgres psql -X -At -d $d -c "select current_database(), count(*) from $T"; done
```

Якщо таблиця в робочій базі існує, але **порожня**:

```bash
sudo -u postgres pg_dump --data-only -t "$T" restore_test \
  | sudo -u postgres psql -X -1 -v ON_ERROR_STOP=1 -d $DB
```

Якщо таблиці **нема зовсім**, та сама команда без `--data-only`. Зовнішні ключі інших таблиць на неї
при цьому не повернуться, тому коли зникло кілька пов'язаних таблиць, краще сценарій 3.

Якщо таблиця **не порожня** і зіпсовані лише деякі рядки, ця команда зупиниться на повторних ключах і нічого не змінить.
Тоді рядки виправляють окремим запитом, порівнюючи з `restore_test`.

## Сценарій 3. База існує, але зіпсована

```bash
# 1. Відключити від неї сайти й перейменувати. Це не стирає даних
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d postgres \
  -c "ALTER DATABASE $DB WITH ALLOW_CONNECTIONS false" \
  -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$DB'" \
  -c "ALTER DATABASE $DB RENAME TO ${DB}_broken"
```

Далі сценарій 4. Якщо перейменування каже, що базою ще користуються, повторити команду.

Передумав і хочеш повернути як було (поки нова база не створена):

```bash
sudo -u postgres psql -X -d postgres -c "ALTER DATABASE ${DB}_broken RENAME TO $DB" \
  -c "ALTER DATABASE $DB WITH ALLOW_CONNECTIONS true"
```

Зіпсовану базу `${DB}_broken` стерти лише через кілька днів, коли все точно гаразд.

## Сценарій 4. Бази нема

**Новий формат** (дамп сам створює базу, власника й налаштування):

```bash
gunzip -c "$F" | sudo -u postgres psql -X -q -v ON_ERROR_STOP=1 -d postgres > /dev/null && echo ГОТОВО
```

**Старий формат** (до 01.01.2027 включно):

```bash
sudo -u postgres psql -X -d postgres -c "CREATE DATABASE $DB TEMPLATE template0 OWNER $OWNER"
gunzip -c "$F" | sudo -u postgres psql -X -q -v ON_ERROR_STOP=1 -d $DB > /dev/null && echo ГОТОВО
```

і для двох баз ще налаштування, яких у старому дампі нема:

```bash
# лише pam_db
sudo -u postgres psql -X -d postgres -c "ALTER DATABASE pam_db SET idle_in_transaction_session_timeout='5min'" \
  -c "ALTER DATABASE pam_db SET idle_session_timeout='5min'"
# лише geodata
sudo -u postgres psql -X -d postgres -c 'ALTER DATABASE geodata SET search_path="$user", public, sde'
```

Якщо команда зупинилась на помилці, база лишилась неповною. Прочитати помилку, усунути причину,
стерти саме цю недороблену базу (`DROP DATABASE`) і повторити.
На ноутбуці `geodata` відновлювалась 3 хв, `pam_db` 39 с, `ct_db` 14 с. На сервері може бути довше.

## Перевірка після відновлення

```bash
sudo -u postgres psql -X -d $DB -c "ANALYZE"
sudo -u postgres psql -X -d $DB -c '\dt' | tail -3
sudo -u postgres psql -X -At -d postgres -c "select datname, pg_get_userbyid(datdba) from pg_database"

# перечитати сайт (так само решту сайтів, що читають ці бази)
kill -HUP $(systemctl show biomon --property=MainPID --value)
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:<порт>/uk/camera-traps/      # 200
journalctl -u biomon -n 50 --no-pager
```

Потім зайти на сайт під собою й відкрити `/uk/admin/users`, `/uk/camera-traps/identify`, `/uk/pam/verification/verify`.

**Що втрачено:** усе, що люди зробили між дампом (02:30 UTC) і аварією. Якщо є `${DB}_broken`, частину можна дістати звідти.
Якщо `biomon_project_db` старіша за `ct_db` і `pam_db`, нові користувачі можуть мати голоси там, але не мати акаунта тут.

Якщо код сайту новіший за дамп, можуть бракувати колонки (помилка 500, `column ... does not exist`).
Для головної бази: `cd <тека biomon> && venv/bin/flask db upgrade`. Для `ct_db` і `pam_db` потрібні
скрипти `scripts/init_*.py`, які запускали після дати дампу, їх перелік у `WORKLOG.md`.

## Сценарій 5. Сервера нема

1. Новий сервер з Ubuntu 24.04. Поставити ті самі версії:
   ```bash
   sudo locale-gen en_US.UTF-8
   sudo apt update && sudo apt install postgresql-16 postgresql-16-postgis-3
   ```
2. Завантажити з Google Drive (через браузер) папку `postgres` з бекапами і скопіювати на сервер, напр. у `~/dumps`.
   Доступ `rclone` був налаштований на старому сервері, тож на новому його ще нема.
3. Ролі, обов'язково до баз. Помилка `role "postgres" already exists` нормальна:
   ```bash
   zcat ~/dumps/globals_roles_*.sql.gz | sudo -u postgres psql -X -d postgres
   ```
4. Кожну базу за сценарієм 4. Порядок довільний.
5. Сайти: код з GitHub (`git clone --recurse-submodules`), `.env` скласти наново. Паролі баз лишилися старі, вони прийшли з ролями.
   Решту (nginx, служби, cron, GeoServer, `server-ops`) налаштувати окремо.
6. Фото й аудіо з бекапу не повернуться. Вони є лише на томі сервера та в локальних архівах.

## Сценарій 6. Потренуватись на ноутбуці

Локальна копія всіх баз живе в WSL на порту 5432. **Порт 5433 веде на робочий сервер.**
У Git Bash, з папки biomon. Команда з `--recreate` стирає локальні зміни:

```bash
export MSYS_NO_PATHCONV=1
bash scripts/restore_test/get_dumps.sh
R=/mnt/c/<шлях до biomon>/scripts/restore_test
D=/mnt/c/<домашня тека>/pg_restore_test/dumps
ALL="biomon_project_db ct_db pam_db sdm_db geodata myproject_db cbm_db wuos_db geoserver_gwc_stats"
wsl -d Ubuntu-24.04 -u root -- bash $R/restore_cluster.sh --recreate $D $ALL
wsl -d Ubuntu-24.04 -u root -- bash $R/roundtrip.sh $D $ALL
venv/Scripts/python scripts/local_db.py scripts.restore_test.smoke_app
```

`IDENTICAL` або `SAME ROWS` означає, що відновлене дорівнює бекапу. Для `geodata` зі старого дампу буде `DIFFERENT (4 lines)`,
це лише інший запис того самого числа. Сайт на копії: `venv\Scripts\python scripts\local_db.py`, http://localhost:5002.

Технічні деталі: [README.md](README.md).
