// Search page script: GET /demo/api/books -> search_books() in library.py
const API_KEY = "sk_live_library_123456";

document.getElementById("search").addEventListener("submit", async e => {
  e.preventDefault();
  const q = document.getElementById("q").value;
  const r = await fetch("/demo/api/books?q=" + encodeURIComponent(q));
  const data = await r.json();
  console.log("results", data);
  document.getElementById("results").innerHTML = data.results.map(b => "<li>" + b + "</li>").join("") || "<li>No books found</li>";
});
