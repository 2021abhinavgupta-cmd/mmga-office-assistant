/* SOP Arcade playbooks. Add a new SOP by adding an entry to window.SOPS.
 * A playable SOP needs `stages`; one without stages shows as "coming soon"
 * (and must also be added to SOP_IDS in backend/routes/sop.py to be played).
 *
 * Stage fields:
 *   title, kicker, mission, why, deliverable
 *   tasks:  [{id, t, xp, tip}]          ids must stay stable (saved progress uses them)
 *   tools:  [{name, url, note}]
 *   special: 'vault' | 'taste' | 'jury'  an extra mini-game on that stage
 *   req:    for 'vault' -> {refs, sources}
 */
window.SOPS = {
  website: {
    id: "website",
    title: "Website Build",
    tagline: "From first reference to Site of the Day.",
    color: "#f5a623",
    stages: [
      {
        id: "brief", title: "Brief & Discovery", kicker: "Know the target",
        mission: "Understand what the site must do, for whom, and by when, before anyone opens Figma.",
        why: "Every great site starts with a clear job. A vague brief is the number one cause of endless revisions.",
        deliverable: "A one-page brief the client has confirmed in writing.",
        tasks: [
          { id: "kickoff", t: "Run the kickoff call: business goal, audience, 3 competitors, must-have pages", xp: 25, tip: "Ask: what should a visitor do in the first 10 seconds? That answer drives the hero." },
          { id: "goal", t: "Write the site's one-line goal and its single primary CTA", xp: 15 },
          { id: "assets", t: "Collect brand assets: logo files, fonts, colours, photos, existing copy", xp: 15, tip: "Ask for vector logos (SVG/AI) and original photos, not screenshots." },
          { id: "sitemap", t: "Draft the sitemap: every page and what it is for", xp: 20 },
          { id: "stack", t: "Choose the build stack (Framer / Webflow / code) and note why", xp: 10, tip: "Framer for fast marketing sites with motion; code when you need custom logic or heavy CMS." },
          { id: "dates", t: "Agree the timeline and each sign-off date with the client", xp: 15 },
        ],
        tools: [
          { name: "Awwwards evaluation", url: "https://www.awwwards.com/about-evaluation/", note: "How the best sites are judged, read it once per project" },
        ],
      },
      {
        id: "refs", title: "Reference Hunt", kicker: "Steal like an artist", special: "vault",
        req: { refs: 15, sources: 4 },
        mission: "Collect at least 15 references from at least 4 different sources and log each one in the Reference Vault with what you would take from it.",
        why: "Taste is built by looking. Designing before collecting references is how sites end up looking like templates.",
        deliverable: "A tagged reference vault and a shared Pinterest board.",
        tasks: [
          { id: "awwwards", t: "Browse Awwwards Sites of the Day from the last 30 days and save your 5 favourites", xp: 20, tip: "Open each one on desktop AND phone. Note the motion, not just the screenshot." },
          { id: "framer", t: "Go through the Framer Gallery / Framer Awards and save 3 sites", xp: 15 },
          { id: "pinterest", t: "Make a Pinterest board for this client and share it with the team", xp: 15 },
          { id: "21st", t: "Shortlist components on 21st.dev: hero, nav, cards, pricing, footer", xp: 15, tip: "Save the component link, not just a picture, so development can reuse it." },
          { id: "tag", t: "Tag every reference by section (hero, nav, type, motion, footer...)", xp: 10 },
          { id: "steal", t: "Write a 'steal this' note on every reference: the exact thing you'd use", xp: 15 },
        ],
        tools: [
          { name: "Awwwards", url: "https://www.awwwards.com/websites/", note: "Sites of the Day, Honorable Mentions, filter by category & colour" },
          { name: "Awwwards SOTD", url: "https://www.awwwards.com/websites/sites_of_the_day/", note: "The daily best of the web" },
          { name: "Framer Gallery", url: "https://www.framer.com/gallery/", note: "Real Framer sites, many with remixable templates" },
          { name: "Pinterest", url: "https://www.pinterest.com/search/pins/?q=website%20design", note: "Mood, layouts, typography, colour" },
          { name: "21st.dev", url: "https://21st.dev/", note: "Ready UI components to reference and build from" },
          { name: "Godly / Recent", url: "https://godly.website/", note: "Curated, motion-heavy sites with video previews" },
          { name: "Land-book", url: "https://land-book.com/", note: "Strictly curated landing pages" },
          { name: "Siteinspire", url: "https://www.siteinspire.com/", note: "Clean, editorial, by style and type" },
          { name: "Mobbin", url: "https://mobbin.com/", note: "Real product flows and mobile screens" },
          { name: "Codrops", url: "https://tympanus.net/codrops/", note: "Motion and interaction experiments with code" },
          { name: "Lapa Ninja", url: "https://www.lapa.ninja/", note: "Landing pages by industry" },
          { name: "Dribbble", url: "https://dribbble.com/", note: "Visual ideas (check they are buildable)" },
        ],
      },
      {
        id: "taste", title: "Taste Lab", kicker: "Choose a direction", special: "taste",
        mission: "Turn the references into one clear design direction: words, type, colour, grid and motion.",
        why: "A direction written down is easy to defend to the client and keeps every page consistent.",
        deliverable: "A one-page stylescape approved by the lead.",
        tasks: [
          { id: "lab", t: "Fill in every field of the Taste Lab below", xp: 20 },
          { id: "type", t: "Test the type pairing at real sizes (hero, H2, body, caption)", xp: 15, tip: "Typewolf and Fonts In Use show pairings working on real sites." },
          { id: "contrast", t: "Check text/background contrast passes AA (4.5:1 for body text)", xp: 15 },
          { id: "stylescape", t: "Build a one-page stylescape / mood board and share it", xp: 25 },
          { id: "approve", t: "Get the lead's approval on the direction", xp: 20 },
        ],
        tools: [
          { name: "Typewolf", url: "https://www.typewolf.com/", note: "Font pairings in the wild" },
          { name: "Fonts In Use", url: "https://fontsinuse.com/", note: "Search a typeface, see it used" },
          { name: "Coolors", url: "https://coolors.co/", note: "Palette building" },
          { name: "Contrast checker", url: "https://webaim.org/resources/contrastchecker/", note: "WCAG contrast check" },
        ],
      },
      {
        id: "structure", title: "Structure & Copy", kicker: "Bones first",
        mission: "Wireframe every page in grey boxes with real copy, desktop and mobile.",
        why: "Fixing structure in a wireframe takes minutes. Fixing it in a finished design takes days.",
        deliverable: "Low-fidelity wireframes approved by the client.",
        tasks: [
          { id: "wire", t: "Wireframe the homepage in grey boxes (no colour, no images)", xp: 25 },
          { id: "job", t: "Give every section one job and one message", xp: 15 },
          { id: "copy", t: "Write real headlines and copy, no lorem ipsum", xp: 20, tip: "Real copy changes layouts. Lorem ipsum hides problems." },
          { id: "mobile", t: "Wireframe the mobile layout of every key page", xp: 20 },
          { id: "cta", t: "Walk the CTA path: every page leads somewhere", xp: 10 },
          { id: "signoff", t: "Client signs off the wireframes", xp: 20 },
        ],
        tools: [
          { name: "Figma", url: "https://www.figma.com/", note: "Wireframes and design" },
        ],
      },
      {
        id: "visual", title: "Visual Design", kicker: "Make it beautiful",
        mission: "Design the homepage first at full quality, then the system, then the other pages.",
        why: "The homepage sets the bar. A component system keeps the rest fast and consistent.",
        deliverable: "Hi-fi designs at desktop, tablet and mobile, approved.",
        tasks: [
          { id: "home", t: "Design the homepage in hi-fi at 1440px", xp: 30 },
          { id: "system", t: "Build the component set: buttons, nav, cards, forms, footer", xp: 25 },
          { id: "responsive", t: "Design tablet (1024) and mobile (390) versions", xp: 25 },
          { id: "states", t: "Design hover, active, focus and empty states", xp: 15 },
          { id: "crit", t: "Internal crit: score it on the four jury criteria with a teammate", xp: 15, tip: "Design, Usability, Creativity, Content. Be honest, it's the cheapest moment to fix things." },
          { id: "approve", t: "Client approves the designs", xp: 20 },
        ],
        tools: [
          { name: "Awwwards collections", url: "https://www.awwwards.com/websites/", note: "Compare your design side by side with winners" },
        ],
      },
      {
        id: "motion", title: "Motion & Interaction", kicker: "Make it feel alive",
        mission: "Plan the motion: a few signature moments, transitions and micro-interactions.",
        why: "Motion is what separates award sites from good ones, but only when it is purposeful and smooth.",
        deliverable: "A motion spec (or prototype) the developer can follow.",
        tasks: [
          { id: "moments", t: "Define 3 signature moments (hero intro, a scroll scene, a hover)", xp: 25 },
          { id: "transitions", t: "Decide page transitions and scroll reveals", xp: 15 },
          { id: "micro", t: "Specify micro-interactions: buttons, links, cursor, menu", xp: 15 },
          { id: "timing", t: "Write timing and easing for each (e.g. 600ms, ease-out)", xp: 10 },
          { id: "reduced", t: "Plan a reduced-motion version for people who turn motion off", xp: 10 },
          { id: "perf", t: "Only animate transform and opacity; check it stays smooth on a phone", xp: 15 },
        ],
        tools: [
          { name: "Codrops", url: "https://tympanus.net/codrops/", note: "Interaction ideas with source code" },
          { name: "GSAP", url: "https://gsap.com/", note: "The standard animation library for code builds" },
        ],
      },
      {
        id: "dev", title: "Development", kicker: "Ship the build",
        mission: "Build it pixel-close to the design, fast, accessible and easy for the client to edit.",
        why: "A beautiful design that loads slowly or breaks on a phone loses the visitor and the award.",
        deliverable: "A working staging site.",
        tasks: [
          { id: "setup", t: "Set up the project, styles and the component library", xp: 20 },
          { id: "build", t: "Build every page from components, matching the design", xp: 30 },
          { id: "cms", t: "Set up CMS collections for anything the client will edit", xp: 15 },
          { id: "forms", t: "Wire up forms and test that submissions arrive", xp: 15 },
          { id: "seo", t: "Add page titles, meta descriptions and Open Graph images", xp: 15 },
          { id: "images", t: "Optimise images (WebP/AVIF, right size, lazy load)", xp: 15 },
          { id: "a11y", t: "Accessibility: alt text, keyboard navigation, visible focus", xp: 15 },
          { id: "analytics", t: "Add analytics and check events fire", xp: 10 },
        ],
        tools: [
          { name: "Framer", url: "https://www.framer.com/", note: "No-code build with motion" },
          { name: "21st.dev", url: "https://21st.dev/", note: "Components for code builds" },
        ],
      },
      {
        id: "launch", title: "QA & Launch", kicker: "Go live",
        mission: "Test everything on real devices, then launch with nothing left to chance.",
        why: "Launch-day bugs are what clients remember. A checklist catches them first.",
        deliverable: "Live site on the client's domain, client confirms.",
        tasks: [
          { id: "browsers", t: "Test in Chrome, Safari and Firefox", xp: 15 },
          { id: "phones", t: "Test on a real iPhone and a real Android phone", xp: 15 },
          { id: "lighthouse", t: "Lighthouse: 90+ on performance, accessibility, best practices, SEO", xp: 25 },
          { id: "links", t: "Click every link and submit every form", xp: 10 },
          { id: "extras", t: "404 page, favicon, Open Graph image in place", xp: 10 },
          { id: "seo", t: "sitemap.xml, robots.txt, remove 'noindex', set up redirects", xp: 15, tip: "Forgetting to remove noindex is the classic launch mistake." },
          { id: "domain", t: "Connect the domain with SSL", xp: 10 },
          { id: "golive", t: "Client gives the final OK, go live", xp: 25 },
        ],
        tools: [
          { name: "PageSpeed Insights", url: "https://pagespeed.web.dev/", note: "Lighthouse in the browser" },
          { name: "OpenGraph preview", url: "https://www.opengraph.xyz/", note: "Check link previews" },
        ],
      },
      {
        id: "jury", title: "Self-Jury & Submit", kicker: "Chase the award", special: "jury",
        mission: "Score the site like an Awwwards jury, write the case study, submit it if it deserves it.",
        why: "Judging your own work against the best sharpens the next build, and awards bring clients.",
        deliverable: "A jury score, a case study, and a short retro.",
        tasks: [
          { id: "score", t: "Score the site on the four Awwwards criteria (below)", xp: 20 },
          { id: "capture", t: "Record a screen capture and take hero screenshots", xp: 15 },
          { id: "case", t: "Write a short case study / social post", xp: 20 },
          { id: "submit", t: "If the score is 7+, submit to Awwwards or the Framer Gallery", xp: 30 },
          { id: "retro", t: "Retro: what worked, what to steal for the next build", xp: 15 },
        ],
        tools: [
          { name: "Submit to Awwwards", url: "https://www.awwwards.com/submit/", note: "Site of the Day starts here" },
          { name: "How Awwwards judges", url: "https://www.awwwards.com/about-evaluation/", note: "Design, Usability, Creativity, Content" },
          { name: "Framer Gallery", url: "https://www.framer.com/gallery/", note: "Get a Framer build featured" },
        ],
      },
    ],
  },
  social:   { id: "social",   title: "Social Media Calendar", tagline: "Strategy, ideation, creatives, posting." },
  branding: { id: "branding", title: "Branding",              tagline: "Essence, stylescape, logo, guidelines." },
  shoot:    { id: "shoot",    title: "Video Shoot",           tagline: "Script, shoot, edit, deliver." },
  content:  { id: "content",  title: "Content Writing",       tagline: "Research, outline, draft, polish." },
};

/* Reference Vault sources (keys are saved with each reference). */
window.SOP_SOURCES = [
  ["awwwards", "Awwwards"], ["framer", "Framer"], ["pinterest", "Pinterest"], ["21st", "21st.dev"],
  ["godly", "Godly / Recent"], ["landbook", "Land-book"], ["siteinspire", "Siteinspire"],
  ["mobbin", "Mobbin"], ["codrops", "Codrops"], ["dribbble", "Dribbble"], ["other", "Other"],
];
window.SOP_SECTIONS = ["Hero", "Navigation", "Typography", "Colour", "Layout", "Motion", "Cards", "Footer", "3D / WebGL", "Mobile"];

/* Level names follow the Awwwards awards ladder. */
window.SOP_LEVELS = [
  [0, "Intern"], [100, "Pixel Pusher"], [300, "Layout Rookie"], [600, "Grid Master"],
  [1000, "Motion Maker"], [1600, "Craftsperson"], [2400, "Honorable Mention"],
  [3500, "Developer Award"], [5000, "Site of the Day"], [7500, "Site of the Month"],
  [10000, "Site of the Year"],
];
