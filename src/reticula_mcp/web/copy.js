// Only copy visible setup text after a click. Manual selection also works offline.
const statusLine = document.createElement("div");
statusLine.className = "copy-status";
statusLine.setAttribute("role", "status");
document.body.append(statusLine);
let clearStatus;
for (const field of document.querySelectorAll("[data-copy]")) {
    const value = field.firstElementChild;
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy " + field.dataset.copy);
    field.append(button);
    let reset;
    button.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(value.textContent);
            button.textContent = "Copied";
            statusLine.classList.remove("manual");
            statusLine.textContent = "Copied " + field.dataset.copy;
        } catch {
            window.getSelection().selectAllChildren(value);
            button.textContent = "Copy";
            statusLine.classList.add("manual");
            statusLine.textContent = "Text selected. Use your device’s Copy command.";
        }
        clearTimeout(reset);
        clearTimeout(clearStatus);
        reset = setTimeout(() => { button.textContent = "Copy"; }, 1800);
        clearStatus = setTimeout(() => { statusLine.textContent = ""; }, 3000);
    });
}
