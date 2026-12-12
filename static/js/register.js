const registerForm = document.getElementById("registerForm");
const usernameInput = document.getElementById("usernameInput");
const submitButton = document.getElementById("submitButton");
const statusMessage = document.getElementById("statusMessage");

function setMessage(text, state) {
    statusMessage.textContent = text;
    // state: "success" | "error" | "loading"
    const classMap = { success: "status-success", error: "status-error", loading: "status-loading" };
    // legacy boolean support: true → error, false → success
    if (typeof state === "boolean") state = state ? "error" : "success";
    statusMessage.className = classMap[state] || "status-success";
}

registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const username = usernameInput.value.trim();
    if (!username) {
        setMessage("Please enter a username.", true);
        return;
    }
    if (/b/i.test(username)) {
        setMessage("Username cannot contain the letter b.", true);
        return;
    }

    submitButton.disabled = true;
    setMessage("Checking username...", "loading");

    try {
        const response = await fetch("/api/register-user", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ username })
        });

        const data = await response.json();

        if (data.status === "exists") {
            setMessage("Name is registered. Please choose a new one.", true);
            return;
        }

        if (data.status === "created") {
            setMessage("Registration successful! Your save file is set to default.", "success");
            showTrainerLinks(username);
            usernameInput.value = "";
            return;
        }

        setMessage(data.message || "Unexpected response from server.", true);
    } catch (error) {
        setMessage("Request failed. Please try again.", true);
    } finally {
        submitButton.disabled = false;
    }
});

function copyText(text, btn) {
    const original = btn.textContent;
    navigator.clipboard.writeText(text).then(() => {
        btn.textContent = "Copied!";
        btn.classList.add("copied");
        setTimeout(() => {
            btn.textContent = original;
            btn.classList.remove("copied");
        }, 1800);
    });
}

function showTrainerLinks(username) {
    const url = `${window.location.origin}/${username}/b.gif`;

    const grid = document.getElementById("trainerLinksGrid");
    grid.innerHTML = `
        <div class="tl-row">
            <input class="tl-input" type="text" readonly value="${url}">
            <button class="tl-copy" data-url="${url}">Copy</button>
        </div>
    `;

    grid.querySelector(".tl-copy").addEventListener("click", (e) => {
        copyText(url, e.currentTarget);
    });

    const panel = document.getElementById("trainerLinks");
    panel.hidden = false;
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
