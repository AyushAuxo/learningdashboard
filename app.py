import os
from flask import Flask, request, jsonify
from databricks.sdk import WorkspaceClient

app = Flask(__name__)
w = WorkspaceClient()

SPACE_ID = "01f19f9db7331e49b2a03636501ed462"  # your Genie Space (Agent) ID

@app.route("/")
def home():
    return "Genie dashboard is running. POST a question to /ask"

@app.route("/ask", methods=["POST"])
def ask():
    question = request.json.get("question", "")
    response = w.genie.start_conversation_and_wait(
        space_id=SPACE_ID,
        content=question
    )
    answer_text = ""
    for attachment in response.attachments:
        if attachment.text:
            answer_text += attachment.text.content
    return jsonify({"answer": answer_text})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
