const chat = document.getElementById("chat");
const form = document.getElementById("chat-form");
const input = document.getElementById("question");
const sendButton = document.getElementById("send-button");
const template = document.getElementById("message-template");

function appendMessage(role, html) {
  const node = template.content.firstElementChild.cloneNode(true);
  node.classList.add(role);
  node.querySelector(".message-role").textContent = role === "user" ? "You" : "Assistant";
  node.querySelector(".message-body").innerHTML = html;
  chat.appendChild(node);
  chat.scrollTop = chat.scrollHeight;
}

function escapeHtml(value) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function formatAssistantMessage(data) {
  const parts = [`<p>${escapeHtml(data.answer)}</p>`];

  if (data.reasoning) {
    parts.push(
      `<div class="meta-block"><div class="meta-title">Reason</div><pre>${escapeHtml(data.reasoning)}</pre></div>`
    );
  }

  if (data.result_preview && data.result_preview.trim()) {
    parts.push(
      `<div class="meta-block"><div class="meta-title">Result preview</div><pre>${escapeHtml(data.result_preview)}</pre></div>`
    );
  }

  if (data.sql && data.sql.trim()) {
    parts.push(
      `<div class="meta-block"><div class="meta-title">SQL used</div><pre>${escapeHtml(data.sql)}</pre></div>`
    );
  }

  return parts.join("");
}

appendMessage(
  "assistant",
  "<p>I am an AI analyst and can help find answers about our database, our metrics, and the performance of those metrics. I will show SQL only when a database query is needed.</p>"
);

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const question = input.value.trim();
  if (!question) {
    return;
  }

  appendMessage("user", `<p>${escapeHtml(question)}</p>`);
  input.value = "";
  input.focus();
  sendButton.disabled = true;
  sendButton.textContent = "Thinking...";

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ question }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Request failed");
    }

    appendMessage("assistant", formatAssistantMessage(data));
  } catch (error) {
    appendMessage(
      "assistant",
      `<p>Failed to get a response.</p><div class="meta-block"><div class="meta-title">Error</div><pre>${escapeHtml(
        error.message
      )}</pre></div>`
    );
  } finally {
    sendButton.disabled = false;
    sendButton.textContent = "Ask";
  }
});
