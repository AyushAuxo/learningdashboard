import os
from flask import Flask, request, render_template_string, jsonify
from databricks.sdk import WorkspaceClient

app = Flask(__name__)
w = WorkspaceClient()

SPACE_ID = "01f19f9db7331e49b2a03636501ed462"   # your Genie Space (Agent) ID
WAREHOUSE_ID = "7474648111256145"                # your Serverless Starter Warehouse ID


def run_sql(query: str):
    """Run a SQL query on the warehouse and return rows as a list of dicts."""
    result = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=query,
        wait_timeout="30s"
    )
    cols = [c.name for c in result.manifest.schema.columns]
    rows = result.result.data_array or []
    return [dict(zip(cols, row)) for row in rows]


@app.route("/api/chart-data")
def chart_data():
    bookings_by_month = run_sql("""
        SELECT date_trunc('month', check_in) AS month, COUNT(*) AS total
        FROM samples.wanderbricks.bookings
        GROUP BY 1 ORDER BY 1
    """)

    revenue_by_property_type = run_sql("""
        SELECT p.property_type, SUM(b.total_amount) AS revenue
        FROM samples.wanderbricks.bookings b
        JOIN samples.wanderbricks.properties p ON b.property_id = p.property_id
        GROUP BY 1 ORDER BY 2 DESC LIMIT 6
    """)

    top_users = run_sql("""
        SELECT u.name, COUNT(b.booking_id) AS bookings
        FROM samples.wanderbricks.bookings b
        JOIN samples.wanderbricks.users u ON b.user_id = u.user_id
        GROUP BY 1 ORDER BY 2 DESC LIMIT 5
    """)

    total_bookings = run_sql("SELECT COUNT(*) AS total FROM samples.wanderbricks.bookings")

    return jsonify({
        "bookings_by_month": bookings_by_month,
        "revenue_by_property_type": revenue_by_property_type,
        "top_users": top_users,
        "total_bookings": total_bookings[0]["total"] if total_bookings else 0
    })


@app.route("/api/ask", methods=["POST"])
def ask():
    question = request.json.get("question", "")
    response = w.genie.start_conversation_and_wait(space_id=SPACE_ID, content=question)
    answer = ""
    for attachment in response.attachments:
        if attachment.text:
            answer += attachment.text.content
    return jsonify({"answer": answer or "No text answer returned for this question."})


PAGE = """
<!doctype html>
<html>
<head>
<title>Wanderbricks Dashboard</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
<style>
  :root {
    --bg: #f9f9f7; --surface: #fcfcfb; --ink: #0b0b0b; --ink-soft: #52514e;
    --line: #e1e0d9; --blue: #2a78d6; --orange: #eb6834; --aqua: #1baf7a;
  }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#0d0d0d; --surface:#1a1a19; --ink:#ffffff; --ink-soft:#c3c2b7;
      --line:#2c2c2a; --blue:#3987e5; --orange:#d95926; --aqua:#199e70; }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    padding: 32px;
  }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .sub { color: var(--ink-soft); margin: 0 0 24px; font-size: 14px; }
  .grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 16px; margin-bottom: 32px;
  }
  .card {
    background: var(--surface); border: 1px solid var(--line);
    border-radius: 10px; padding: 16px;
  }
  .card h3 { margin: 0 0 12px; font-size: 13px; color: var(--ink-soft);
    text-transform: uppercase; letter-spacing: .03em; }
  .stat-value { font-size: 40px; font-weight: 600; }
  .ask-section {
    background: var(--surface); border: 1px solid var(--line);
    border-radius: 10px; padding: 24px; max-width: 700px;
  }
  .ask-section h2 { margin: 0 0 14px; font-size: 17px; }
  .ask-row { display: flex; gap: 8px; }
  .ask-row input {
    flex: 1; padding: 10px 12px; font-size: 15px;
    border: 1px solid var(--line); border-radius: 8px;
    background: var(--bg); color: var(--ink);
  }
  .ask-row button {
    padding: 10px 18px; font-size: 15px; border: none; border-radius: 8px;
    background: var(--blue); color: white; cursor: pointer;
  }
  .ask-row button:hover { opacity: .9; }
  #answer-box { margin-top: 16px; font-size: 15px; line-height: 1.5; white-space: pre-wrap; }
  #answer-box.loading { color: var(--ink-soft); font-style: italic; }
</style>
</head>
<body>
  <h1>Wanderbricks Analytics</h1>
  <p class="sub">Data as of the latest snapshot in samples.wanderbricks</p>

  <div class="grid">
    <div class="card">
      <h3>Total Bookings</h3>
      <div class="stat-value" id="total-bookings">–</div>
    </div>
    <div class="card">
      <h3>Bookings by Month</h3>
      <canvas id="chart-bookings"></canvas>
    </div>
    <div class="card">
      <h3>Revenue by Property Type</h3>
      <canvas id="chart-revenue"></canvas>
    </div>
    <div class="card">
      <h3>Top 5 Users by Bookings</h3>
      <canvas id="chart-users"></canvas>
    </div>
  </div>

  <div class="ask-section">
    <h2>Ask Genie</h2>
    <div class="ask-row">
      <input type="text" id="question" placeholder="e.g. which property type earned the most last quarter?">
      <button onclick="askGenie()">Ask</button>
    </div>
    <div id="answer-box"></div>
  </div>

<script>
async function loadCharts() {
  const res = await fetch('/api/chart-data');
  const data = await res.json();

  document.getElementById('total-bookings').textContent = data.total_bookings;

  new Chart(document.getElementById('chart-bookings'), {
    type: 'bar',
    data: {
      labels: data.bookings_by_month.map(r => r.month),
      datasets: [{ data: data.bookings_by_month.map(r => r.total), backgroundColor: '#2a78d6', borderRadius: 4 }]
    },
    options: { plugins: { legend: { display: false } } }
  });

  new Chart(document.getElementById('chart-revenue'), {
    type: 'bar',
    data: {
      labels: data.revenue_by_property_type.map(r => r.property_type),
      datasets: [{ data: data.revenue_by_property_type.map(r => r.revenue), backgroundColor: '#eb6834', borderRadius: 4 }]
    },
    options: { plugins: { legend: { display: false } } }
  });

  new Chart(document.getElementById('chart-users'), {
    type: 'bar',
    data: {
      labels: data.top_users.map(r => r.name),
      datasets: [{ data: data.top_users.map(r => r.bookings), backgroundColor: '#1baf7a', borderRadius: 4 }]
    },
    options: { indexAxis: 'y', plugins: { legend: { display: false } } }
  });
}
loadCharts();

async function askGenie() {
  const question = document.getElementById('question').value;
  const box = document.getElementById('answer-box');
  box.className = 'loading';
  box.textContent = 'Asking Genie...';
  const res = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question })
  });
  const data = await res.json();
  box.className = '';
  box.textContent = data.answer;
}
</script>
</body>
</html>
"""


@app.route("/")
def home():
    return render_template_string(PAGE)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))        SELECT user_id, COUNT(*) AS bookings
        FROM samples.wanderbricks.bookings
        GROUP BY 1 ORDER BY 2 DESC LIMIT 5
    """)
    total_bookings = run_sql("SELECT COUNT(*) AS total FROM samples.wanderbricks.bookings")

    return jsonify({
        "bookings_by_month": bookings_by_month,
        "revenue_by_property_type": revenue_by_property_type,
        "top_users": top_users,
        "total_bookings": total_bookings[0]["total"] if total_bookings else 0
    })

@app.route("/api/ask", methods=["POST"])
def ask():
    question = request.json.get("question", "")
    response = w.genie.start_conversation_and_wait(space_id=SPACE_ID, content=question)
    answer = ""
    for attachment in response.attachments:
        if attachment.text:
            answer += attachment.text.content
    return jsonify({"answer": answer or "No text answer returned for this question."})

PAGE = """
<!doctype html>
<html>
<head>
<title>Wanderbricks Dashboard</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
<style>
  :root {
    --bg: #f9f9f7; --surface: #fcfcfb; --ink: #0b0b0b; --ink-soft: #52514e;
    --line: #e1e0d9; --blue: #2a78d6; --orange: #eb6834; --aqua: #1baf7a;
  }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#0d0d0d; --surface:#1a1a19; --ink:#ffffff; --ink-soft:#c3c2b7;
      --line:#2c2c2a; --blue:#3987e5; --orange:#d95926; --aqua:#199e70; }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    padding: 32px;
  }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .sub { color: var(--ink-soft); margin: 0 0 24px; font-size: 14px; }
  .grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 16px; margin-bottom: 32px;
  }
  .card {
    background: var(--surface); border: 1px solid var(--line);
    border-radius: 10px; padding: 16px;
  }
  .card h3 { margin: 0 0 12px; font-size: 13px; color: var(--ink-soft);
    text-transform: uppercase; letter-spacing: .03em; }
  .stat-value { font-size: 40px; font-weight: 600; }
  .ask-section {
    background: var(--surface); border: 1px solid var(--line);
    border-radius: 10px; padding: 24px; max-width: 700px;
  }
  .ask-section h2 { margin: 0 0 14px; font-size: 17px; }
  .ask-row { display: flex; gap: 8px; }
  .ask-row input {
    flex: 1; padding: 10px 12px; font-size: 15px;
    border: 1px solid var(--line); border-radius: 8px;
    background: var(--bg); color: var(--ink);
  }
  .ask-row button {
    padding: 10px 18px; font-size: 15px; border: none; border-radius: 8px;
    background: var(--blue); color: white; cursor: pointer;
  }
  .ask-row button:hover { opacity: .9; }
  #answer-box { margin-top: 16px; font-size: 15px; line-height: 1.5; white-space: pre-wrap; }
  #answer-box.loading { color: var(--ink-soft); font-style: italic; }
</style>
</head>
<body>
  <h1>Wanderbricks Analytics</h1>
  <p class="sub">Data as of the latest snapshot in samples.wanderbricks</p>

  <div class="grid">
    <div class="card">
      <h3>Total Bookings</h3>
      <div class="stat-value" id="total-bookings">–</div>
    </div>
    <div class="card">
      <h3>Bookings by Month</h3>
      <canvas id="chart-bookings"></canvas>
    </div>
    <div class="card">
      <h3>Revenue by Property Type</h3>
      <canvas id="chart-revenue"></canvas>
    </div>
    <div class="card">
      <h3>Top 5 Users by Bookings</h3>
      <canvas id="chart-users"></canvas>
    </div>
  </div>

  <div class="ask-section">
    <h2>Ask Genie</h2>
    <div class="ask-row">
      <input type="text" id="question" placeholder="e.g. which property type earned the most last quarter?">
      <button onclick="askGenie()">Ask</button>
    </div>
    <div id="answer-box"></div>
  </div>

<script>
async function loadCharts() {
  const res = await fetch('/api/chart-data');
  const data = await res.json();

  document.getElementById('total-bookings').textContent = data.total_bookings;

  new Chart(document.getElementById('chart-bookings'), {
    type: 'bar',
    data: {
      labels: data.bookings_by_month.map(r => r.month),
      datasets: [{ data: data.bookings_by_month.map(r => r.total), backgroundColor: '#2a78d6', borderRadius: 4 }]
    },
    options: { plugins: { legend: { display: false } } }
  });

  new Chart(document.getElementById('chart-revenue'), {
    type: 'bar',
    data: {
      labels: data.revenue_by_property_type.map(r => r.property_type),
      datasets: [{ data: data.revenue_by_property_type.map(r => r.revenue), backgroundColor: '#eb6834', borderRadius: 4 }]
    },
    options: { plugins: { legend: { display: false } } }
  });

  new Chart(document.getElementById('chart-users'), {
    type: 'bar',
    data: {
      labels: data.top_users.map(r => String(r.user_id)),
      datasets: [{ data: data.top_users.map(r => r.bookings), backgroundColor: '#1baf7a', borderRadius: 4 }]
    },
    options: { indexAxis: 'y', plugins: { legend: { display: false } } }
  });
}
loadCharts();

async function askGenie() {
  const question = document.getElementById('question').value;
  const box = document.getElementById('answer-box');
  box.className = 'loading';
  box.textContent = 'Asking Genie...';
  const res = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question })
  });
  const data = await res.json();
  box.className = '';
  box.textContent = data.answer;
}
</script>
</body>
</html>
"""

@app.route("/")
def home():
    return render_template_string(PAGE)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
