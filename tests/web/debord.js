// Ce qui dépasse du bord droit de l'écran : les éléments fautifs, par leur
// nom ; rien quand tout tient. Mesuré avec les polices de cet appareil, puis
// avec des polices larges (Verdana, ou DejaVu Sans sous Linux) : le
// 29/12/2026, une adresse de page tenait sur le PC et débordait sur GitHub.
const past = (page) => page.evaluate(() => {
  const more = document.documentElement.scrollWidth - innerWidth;
  if (more <= 0) return [];
  const held = (e) => {                 // dans un cadre qui défile ou qui coupe : il ne pousse pas la page
    for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) {
      if (getComputedStyle(p).overflowX !== "visible") return true;
    }
    return false;
  };
  const guilty = [...document.body.querySelectorAll("*")].filter((e) => {
    const box = e.getBoundingClientRect();
    return box.width && box.right > innerWidth + 0.5 && !held(e);
  });
  return [`${more} px de trop`, ...guilty.slice(-6).map((e) => `${e.tagName.toLowerCase()}.${e.className} : ${e.textContent.trim().slice(0, 60)}`)];
});

export async function overflowing(page) {
  const here = await past(page);
  const wide = await page.addStyleTag({ content: "* { font-family: Verdana, 'DejaVu Sans', sans-serif !important; }" });
  const there = await past(page);
  await wide.evaluate((e) => e.remove());
  return [...here, ...there];
}
