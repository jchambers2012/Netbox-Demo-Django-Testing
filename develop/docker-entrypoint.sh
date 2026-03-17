#!/bin/bash
# wait till postgres is ready for a max of 10 minutes
echo "🐘 Waiting for PostgreSQL to be ready"
CMD=$(cat <<EOF
import socket
import time
import os


port = int(os.environ.get("DB_PORT", "5432")) # 5432

s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
i = 0
delay = 10
while True:
    try:
        s.connect(( os.environ.get("DB_HOST", "localhost"), port))
        s.close()
        break
    except socket.error as ex:
        i += 1
        if i > 1200:
            print("🐘 PostgreSQL not ready after 10 minutes")
            raise ex
        print(f"🐘 PostgreSQL not ready yet - waiting for {i * delay } seconds")
        time.sleep(delay)
print(f"🐘 PostgreSQL is ready - it took {i*delay} seconds")
EOF
)
python3 -c "$CMD"

# Check if update is needed
if ! ./manage.py migrate --check >/dev/null 2>&1; then
  echo "⚙️ Applying database migrations"
  ./manage.py migrate --no-input
  echo "⚙️ Running trace_paths"
  ./manage.py trace_paths --no-input
  echo "⚙️ Removing stale content types"
  ./manage.py remove_stale_contenttypes --no-input
  echo "⚙️ Removing expired user sessions"
  ./manage.py clearsessions
  echo "⚙️ Building search index (lazy)"
  ./manage.py reindex --lazy
fi

echo "⚙️ Collecting Static"
./manage.py collectstatic --no-input

# Create Superuser if required
if [ "$SKIP_SUPERUSER" == "true" ]; then
  echo "↩️ Skip creating the superuser"
else
  ./manage.py shell --interface python <<END
from users.models import Token, User
if not User.objects.filter(username='${SUPERUSER_NAME}'):
    u = User.objects.create_superuser('${SUPERUSER_NAME}', '${SUPERUSER_EMAIL}', '${SUPERUSER_PASSWORD}')
    Token.objects.create(user=u, key='${SUPERUSER_API_TOKEN}')
END

  echo "💡 Superuser Username: ${SUPERUSER_NAME}, E-Mail: ${SUPERUSER_EMAIL}"
fi
