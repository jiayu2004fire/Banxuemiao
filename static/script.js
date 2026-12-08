/* ============================================================
   课堂页面交互：模式选择 + fetch 调用 /api/chat + 消息渲染
   ============================================================ */

(function () {
    "use strict";

    const classroom = document.querySelector(".classroom");
    if (!classroom) {
        return;
    }

    const conversationId = classroom.dataset.conversationId;
    const form = document.querySelector("#chat-form");
    const input = document.querySelector("#question");
    const sendBtn = document.querySelector("#send-btn");
    const list = document.querySelector("#message-list");
    const clearBtn = document.querySelector("#clear-btn");
    const titleEl = document.querySelector("#chat-title");
    const modeRow = document.querySelector("#mode-row");
    const currentModeEl = document.querySelector("#current-mode");

    let currentMode = "综合问答";
    let sending = false;

    /* ---------- 工具函数 ---------- */

    function scrollToBottom() {
        list.scrollTop = list.scrollHeight;
    }

    function nowTime() {
        const d = new Date();
        return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
    }

    function clearEmptyState() {
        const empty = document.querySelector("#empty-state");
        if (empty) {
            empty.remove();
        }
    }

    function createMessage(role, content) {
        const wrap = document.createElement("div");
        wrap.className = "msg msg-" + role;

        const avatar = document.createElement("div");
        avatar.className = "msg-avatar";
        avatar.textContent = role === "user" ? "我" : "喵";

        const body = document.createElement("div");
        body.className = "msg-body";

        const bubble = document.createElement("div");
        bubble.className = "msg-bubble";
        bubble.textContent = content;

        const time = document.createElement("div");
        time.className = "msg-time";
        time.textContent = nowTime();

        body.appendChild(bubble);
        body.appendChild(time);
        wrap.appendChild(avatar);
        wrap.appendChild(body);

        return wrap;
    }

    function appendMessage(role, content) {
        clearEmptyState();
        const node = createMessage(role, content);
        list.appendChild(node);
        scrollToBottom();
        return node;
    }

    function appendPending() {
        clearEmptyState();

        const wrap = document.createElement("div");
        wrap.className = "msg msg-assistant msg-pending";

        const avatar = document.createElement("div");
        avatar.className = "msg-avatar";
        avatar.textContent = "师";

        const body = document.createElement("div");
        body.className = "msg-body";

        const bubble = document.createElement("div");
        bubble.className = "msg-bubble";
        bubble.innerHTML = '<span class="dots"><i></i><i></i><i></i></span> 老师正在想…';

        body.appendChild(bubble);
        wrap.appendChild(avatar);
        wrap.appendChild(body);
        list.appendChild(wrap);
        scrollToBottom();

        return wrap;
    }

    function showToast(message) {
        const header = document.querySelector(".topbar");
        let area = document.querySelector(".flash-area");

        if (!area) {
            area = document.createElement("div");
            area.className = "flash-area";

            if (header && header.parentNode) {
                header.insertAdjacentElement("afterend", area);
            } else {
                document.body.insertBefore(area, document.body.firstElementChild);
            }
        }

        const item = document.createElement("div");
        item.className = "flash flash-error";
        item.textContent = message;
        area.appendChild(item);

        setTimeout(function () {
            item.remove();
        }, 6000);
    }

    function setSending(state) {
        sending = state;
        sendBtn.disabled = state;
        sendBtn.textContent = state ? "思考中…" : "发送";
    }

    /* ---------- 模式选择 ---------- */

    if (modeRow) {
        modeRow.addEventListener("click", function (event) {
            const chip = event.target.closest(".mode-chip");
            if (!chip) {
                return;
            }

            modeRow.querySelectorAll(".mode-chip").forEach(function (item) {
                item.classList.remove("is-active");
            });
            chip.classList.add("is-active");

            currentMode = chip.dataset.mode;
            if (currentModeEl) {
                currentModeEl.textContent = currentMode;
            }
        });
    }

    /* ---------- 快捷提问 ---------- */

    document.querySelectorAll("[data-prompt]").forEach(function (button) {
        button.addEventListener("click", function () {
            input.value = button.dataset.prompt;
            input.focus();
            autoGrow();
        });
    });

    /* ---------- 输入框行为 ---------- */

    function autoGrow() {
        input.style.height = "auto";
        input.style.height = Math.min(input.scrollHeight, 180) + "px";
    }

    input.addEventListener("input", autoGrow);

    input.addEventListener("keydown", function (event) {
        // isComposing：中文输入法选词时按 Enter 不应该直接发送
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    /* ---------- 提交提问 ---------- */

    form.addEventListener("submit", async function (event) {
        event.preventDefault();

        if (sending) {
            return;
        }

        const question = input.value.trim();

        if (!question) {
            showToast("先写一个问题吧");
            return;
        }

        appendMessage("user", question);

        if (titleEl && titleEl.textContent.trim() === "新的对话") {
            titleEl.textContent = question.slice(0, 30);
        }

        input.value = "";
        autoGrow();
        setSending(true);

        const pending = appendPending();

        try {
            const response = await fetch("/api/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    question: question,
                    learning_mode: currentMode,
                    conversation_id: conversationId
                })
            });

            if (response.status === 401) {
                window.location.href = "/login?next=/";
                return;
            }

            const data = await response.json();

            if (!response.ok || data.code !== 200) {
                throw new Error(data.message || "回答失败，请稍后再试");
            }

            pending.remove();
            appendMessage("assistant", data.data.answer);

            // 后端已经写入 MySQL，这里只刷新左上角的时间即可
            if (data.data.question_type) {
                console.info("intent:", data.data.question_type, "elapsed:", data.data.elapsed_ms + "ms");
            }
        } catch (error) {
            pending.remove();
            showToast(error.message || "网络异常，请检查服务是否启动");
        } finally {
            setSending(false);
            input.focus();
        }
    });

    /* ---------- 清空对话 ---------- */

    if (clearBtn) {
        clearBtn.addEventListener("click", async function () {
            if (!window.confirm("清空后，这段对话的消息和记录都会被删除，确定吗？")) {
                return;
            }

            clearBtn.disabled = true;

            try {
                const response = await fetch("/api/clear", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ conversation_id: conversationId })
                });

                const data = await response.json();

                if (!response.ok || data.code !== 200) {
                    throw new Error(data.message || "清空失败");
                }

                window.location.reload();
            } catch (error) {
                showToast(error.message || "清空失败，请稍后再试");
                clearBtn.disabled = false;
            }
        });
    }

    /* ---------- 初始化 ---------- */

    scrollToBottom();
    autoGrow();
    input.focus();
})();
