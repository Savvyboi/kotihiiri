// Themes (site/DESIGN.md, site/KOTI.md): koti light, dark and soft (low contrast), whose colours
// come from /koti/<id>.css (src/lib/koti.ts), plus high contrast for readers whose system asks for
// more contrast. Stylesheets write their dark rules once, inside `@media (prefers-color-scheme:
// dark)`, and their high-contrast rules once, inside `@media (prefers-contrast: more)`. This plugin
// makes the header's theme buttons able to override the system settings: each such block applies
// only when the reader has not picked another theme (`<html data-theme="light|dark|soft">`), and a
// copy outside the media query applies whenever data-theme names it ("contrast" is set only from
// the system setting, Base.astro). Without JavaScript nothing sets data-theme and the system
// settings decide. Soft is built on the light rules, so dark blocks do not apply under it.
const THEMES = [
  { query: /prefers-color-scheme:\s*dark/, name: 'dark', others: ['light', 'soft', 'contrast'] },
  { query: /prefers-contrast:\s*more/, name: 'contrast', others: ['light', 'dark', 'soft'] },
];

// `:root` and `[data-city=…]` name the <html> element itself (data-city is set there), so the
// condition joins them as one compound selector; anything else becomes a descendant.
function scope(selector, cond) {
  return selector.split(',').map((raw) => {
    const s = raw.trim();
    if (s.startsWith(':root')) return `:root${cond}${s.slice(5)}`;
    if (s.startsWith('html')) return `html${cond}${s.slice(4)}`;
    if (s.startsWith('[data-city')) return `:root${cond}${s}, :root${cond} ${s}`;
    return `:root${cond} ${s}`;
  }).join(', ');
}

const themeToggle = () => ({
  postcssPlugin: 'kotihiiri-theme-toggle',
  Once(root) {
    root.walkAtRules('media', (at) => {
      const theme = THEMES.find((th) => th.query.test(at.params));
      if (!theme || at.__themed) return;
      at.__themed = true;
      // Vite can run the plugins twice over one stylesheet: a block already scoped is left alone.
      let done = false;
      at.walkRules((rule) => { if (rule.selector.includes('data-theme')) done = true; });
      if (done) return;
      const unless = theme.others.map((o) => `:not([data-theme="${o}"])`).join('');
      const forced = [];
      at.walkRules((rule) => {
        if (rule.parent?.type === 'atrule' && /keyframes/.test(rule.parent.name)) return;
        const original = rule.selector;
        rule.selector = scope(original, unless);
        forced.push(rule.clone({ selector: scope(original, `[data-theme="${theme.name}"]`) }));
      });
      // Other conditions in the same query (`screen and (…)`) still apply to the copy.
      const rest = at.params.replace(new RegExp(`(and\\s*)?\\(\\s*${theme.query.source}\\s*\\)(\\s*and)?`), '').trim();
      if (rest) {
        const copy = at.clone({ params: rest });
        copy.__themed = true;
        copy.removeAll();
        copy.append(forced);
        at.after(copy);
      } else {
        at.after(forced);
      }
    });
  },
});
themeToggle.postcss = true;

export default { plugins: [themeToggle()] };
