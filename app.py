import os
from flask import Flask, request, render_template, jsonify
from databricks.sdk import WorkspaceClient

app = Flask(__name__)
w = WorkspaceClient()

SPACE_ID = "01f19f9db7331e49b2a03636501ed462"
WAREHOUSE_ID = "7474648111256145"


def run_sql(query: str):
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


@app.route("/")
def home():
    return render_template("index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
