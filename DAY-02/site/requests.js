// The browser records everything it downloads. List it on the page.
window.addEventListener("load", () => {
  const list = document.getElementById("requests");
  const files = performance.getEntriesByType("resource").map((entry) => entry.name);
  for (const address of [location.href, ...files]) {
    const item = document.createElement("li");
    item.textContent = "GET " + new URL(address).pathname;
    list.append(item);
  }
});
