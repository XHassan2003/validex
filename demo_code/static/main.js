// Front end for the library site (practice code)
const API_KEY = "sk_live_library_123456";

async function search(q) {
  const r = await fetch("/api/books?q=" + encodeURIComponent(q));
  const books = await r.json();
  console.log("results", books);
  document.getElementById("results").innerHTML = books.map(b => "<li>" + b + "</li>").join("");
}
