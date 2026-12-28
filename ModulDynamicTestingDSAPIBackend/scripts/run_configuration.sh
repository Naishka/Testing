#!/usr/bin/env bash
# Из каталога бэкенда: API=http://127.0.0.1:5050/api/v1 bash scripts/run_configuration.sh generation 1
set -euo pipefail
: "${API:?Укажите базовый URL API}"
kind=${1:?Укажите generation или testing}
id=${2:?Укажите числовой ID конфигурации}
[[ $id =~ ^[1-9][0-9]*$ ]] || { echo "ID должен быть положительным целым числом" >&2; exit 2; }
for tool in curl jq; do
  command -v "$tool" >/dev/null || { echo "Установите $tool" >&2; exit 2; }
done
mkdir -p results
args=(-X POST)
case "$kind" in
  generation) field=run_id ;;
  testing)
    field=session_id
    attempt=$(python3 -c 'import uuid; print(uuid.uuid4())')
    echo "X-Launch-Attempt=$attempt"
    args+=(-H "X-Launch-Attempt: $attempt")
    ;;
  *) echo "Выберите generation или testing" >&2; exit 2 ;;
esac
base="${API%/}/$kind"
job=$(curl -fsS --max-time 60 "${args[@]}" "$base/start/$id" |
      jq -er --arg key "$field" '.[$key]')
[[ $job =~ ^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$ ]] ||
  { echo "Сервер не вернул UUID запуска" >&2; exit 1; }
echo "$field=$job"
deadline=$((SECONDS + 1800))
while (( SECONDS < deadline )); do
  state=$(curl -fsS --max-time 30 "$base/check/$job")
  status=$(jq -er '.status' <<<"$state")
  echo "$status $(jq -r '.progress // 0' <<<"$state")%"
  case "$status" in
    completed)
      tmp=$(mktemp "results/$job.XXXXXX")
      trap 'rm -f "$tmp"' EXIT
      curl -fsS --max-time 300 "$base/results/$job" -o "$tmp"
      mv "$tmp" "results/$job.json"
      echo "Результат сохранён в results/$job.json"
      exit 0 ;;
    pending|running|cancelling) sleep 5 ;;
    *) jq '{status,error}' <<<"$state" >&2; exit 1 ;;
  esac
done
echo "Ожидание истекло. Продолжите опрос $base/check/$job" >&2
exit 1
