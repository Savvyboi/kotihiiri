// Light and dark themes (site/DESIGN.md). Stylesheets write their dark colours once, inside
// `@media (prefers-color-scheme: dark)`. This plugin makes the header's theme button able to
// override the system setting: each such block applies only when the reader has not picked
// light (`<html data-theme="light">`), and a copy outside the media query applies whenever
// they picked dark (`<html data-theme="dark">`). Without JavaScript nothing sets data-theme and
// the system setting decides, as before.
const DARK = /prefers-color-scheme:\s*dark/;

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
      if (!DARK.test(at.params) || at.__themed) return;
      at.__themed = true;
      // Vite can run the plugins twice over one stylesheet: a block already scoped is left alone.
      let done = false;
      at.walkRules((rule) => { if (rule.selector.includes('data-theme')) done = true; });
      if (done) return;
      const forced = [];
      at.walkRules((rule) => {
        if (rule.parent?.type === 'atrule' && /keyframes/.test(rule.parent.name)) return;
        const original = rule.selector;
        rule.selector = scope(original, ':not([data-theme="light"])');
        forced.push(rule.clone({ selector: scope(original, '[data-theme="dark"]') }));
      });
      // Other conditions in the same query (`screen and (…)`) still apply to the copy.
      const rest = at.params.replace(/(and\s*)?\(\s*prefers-color-scheme:\s*dark\s*\)(\s*and)?/, '').trim();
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
