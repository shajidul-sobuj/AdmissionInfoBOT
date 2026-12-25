/**
 * Without JavaScript the streamed page content stays in Next's hidden `S:n` holders at the end of
 * the body. The rules sit in Tailwind's first layer: only an earlier layer beats its own important
 * `[hidden]` rule. This shows the ones that hold page content (not the search dialog) in the page column.
 */
export const noScriptCss = `@layer theme{
.loading,.notice-bar .icon-btn{display:none!important}
.shell{display:block!important;min-height:0!important}
.main-col{padding-bottom:0!important}
div[hidden][id^="S:"]:has(h1,h2,.card,.empty,.ticket,.uni-card):not(:has(dialog)){display:block!important;max-width:1104px;margin:0 auto;padding:0 16px 96px}
@media (min-width:1024px){.sidebar{position:fixed!important;width:var(--sidebar-w)!important}.main-col{margin-left:var(--sidebar-w)!important}div[hidden][id^="S:"]{margin-left:var(--sidebar-w)!important;padding:0 32px 32px!important}}}`;

export const THEME_KEY = "ail.theme";

/**
 * Runs in <head> before the first paint: sets the theme (stored choice, else the
 * system's) and marks a returning student, so neither one flashes.
 */
export const themeScript = `(function(){
var c=document.documentElement.classList,t=null;
try{t=localStorage.getItem("${THEME_KEY}")}catch(e){}
if(t==="dark"||(t!=="light"&&matchMedia("(prefers-color-scheme: dark)").matches))c.add("dark");
try{var p=JSON.parse(localStorage.getItem("ail.plan.v1"));if(p&&p.group&&p.ssc&&p.hsc)c.add("has-profile")}catch(e){}
try{if(localStorage.getItem("ail.notices.v1"))c.add("has-seen")}catch(e){}
})()`;
