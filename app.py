import os
from flask import Flask, request, jsonify, render_template_string
import psycopg
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
DATABASE_URL = os.environ.get("DATABASE_URL")

# Próg alarmu temperatury w °C (możesz zmienić na np. 28.0)
PROG_TEMP = 27.0


def get_conn():
    return psycopg.connect(DATABASE_URL)


@app.route("/api/pomiar", methods=["POST"])
def odbierz_pomiar():
    dane = request.get_json(silent=True) or {}
    if "temp1" not in dane:
        return jsonify({"blad": "Brakuje pola temp1"}), 400

    t1 = round(float(dane["temp1"]), 2)
    # Na razie mamy 1 czujnik, więc do kolumny temp_2 wstawiamy to samo co t1,
    # a roznica_temp = 0.0 i srednia_temp = t1 (łatwo potem rozbudować o 2. czujnik)
    t2 = t1
    roznica = 0.0
    srednia = t1
    alarm = t1 > PROG_TEMP

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO pomiary_temp (temp_1, temp_2, roznica_temp, srednia_temp, alarm)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id;
                """,
                (t1, t2, roznica, srednia, alarm),
            )
            nowe_id = cur.fetchone()[0]

            # Przetwarzanie w SQL: średnia z ostatnich 10 odczytów
            cur.execute(
                """
                SELECT ROUND(AVG(temp_1), 2)
                FROM (
                    SELECT temp_1 FROM pomiary_temp ORDER BY id DESC LIMIT 10
                ) ostatnie;
                """
            )
            srednia_10 = float(cur.fetchone()[0])
        conn.commit()

    return jsonify({
        "id": nowe_id,
        "temp1": t1,
        "srednia_z_10": srednia_10,
        "alarm": alarm,
        "komunikat": "ALARM: Za wysoka temperatura!" if alarm else "OK",
    })


HTML = """
<!doctype html>
<html lang="pl">
<head>
  <meta charset="utf-8">
  <meta http-equiv="refresh" content="5">
  <title>ESP32 - pomiary temperatury</title>
  <style>
    body { font-family: Arial, sans-serif; max-width: 850px; margin: 30px auto; padding: 0 15px; }
    table { width: 100%; border-collapse: collapse; margin-top: 20px; }
    th, td { border: 1px solid #ccc; padding: 8px; text-align: center; }
    th { background: #f2f2f2; }
    .alarm { background: #ffd6d6; font-weight: bold; }
  </style>
</head>
<body>
  <h1>Odczyty z ESP32 (próg alarmu: {{ prog }} °C)</h1>
  <table>
    <tr>
      <th>ID</th>
      <th>Temperatura (°C)</th>
      <th>Średnia (°C)</th>
      <th>Alarm</th>
      <th>Czas</th>
    </tr>
    {% for r in wiersze %}
    <tr class="{{ 'alarm' if r[3] else '' }}">
      <td>{{ r[0] }}</td>
      <td>{{ r[1] }}</td>
      <td>{{ r[2] }}</td>
      <td>{{ 'TAK' if r[3] else 'NIE' }}</td>
      <td>{{ r[4].strftime('%Y-%m-%d %H:%M:%S') }}</td>
    </tr>
    {% endfor %}
  </table>
</body>
</html>
"""


@app.route("/")
def strona():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, temp_1, srednia_temp, alarm, utworzono
                FROM pomiary_temp
                ORDER BY id DESC
                LIMIT 20;
                """
            )
            wiersze = cur.fetchall()
    return render_template_string(HTML, wiersze=wiersze, prog=PROG_TEMP)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)