for (const image of document.querySelectorAll(".book-cover img")) {
  const showFallback = () => {
    image.hidden = true;
    image.parentElement.classList.add("is-missing");
    image.parentElement.querySelector(".cover-fallback").hidden = false;
  };
  image.addEventListener("error", showFallback, { once: true });
  if (image.complete && image.naturalWidth === 0) showFallback();
}
