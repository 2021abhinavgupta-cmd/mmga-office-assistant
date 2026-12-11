/* Communication designer test: the questions and how long each one lasts.
   Same engine and look as the content writing test (content-test.html); only the questions differ.
   Reviewer notes ("what to look for") are NOT here (anyone could read this file);
   they live on the server in backend/content_test_key.py and go into the emailed sheet.
   Field options are documented at the top of content-test-config.js. */
window.CONTENT_TEST = {
  formId: 'communication_designer_test_review',
  sections: {
    W: 'Warm up', P: 'The basics', D: 'Design priorities', V: 'Your taste', M: 'Your time', I: 'AI', S: 'Real situations'
  },
  questions: [
    { id: 'Q0', sec: 'W', t: 30, prompt: 'Type this sentence as fast as you can: "Vada pav at Ghatkopar station tastes better after a bad day."', target: 'Vada pav at Ghatkopar station tastes better after a bad day.', fields: [{ k: 'text', multi: true, rows: 2, placeholder: 'Start typing…' }] },
    { id: 'P1', sec: 'P', t: 45, prompt: 'Money talk, zero awkwardness. What was your last CTC, and what are you expecting?', fields: [{ k: 'cur', label: 'Last CTC (₹ per year)', max: 40, placeholder: 'e.g. 4.2 LPA, or "fresher"' }, { k: 'exp', label: 'Expected CTC (₹ per year)', max: 40, placeholder: 'e.g. 6 LPA' }] },
    { id: 'P2', sec: 'P', t: 30, prompt: 'How did you hear about MMGA?', fixed: true, opts: [['Instagram', 'Instagram'], ['LinkedIn', 'LinkedIn'], ['Friend', 'A friend, or someone at MMGA'], ['Portal', 'A job portal'], ['College', 'College placement'], ['Other', 'Somewhere else']], fields: [{ k: 'detail', label: 'Tell us more, optional', max: 140 }] },

    { id: 'D1', sec: 'D', t: 150, prompt: "You've just received a new design brief. What would you prioritise first to make sure the final design is effective and visually strong? Put these in order, from most important (top) to least important (bottom), then answer the three questions below.", rank: ['Concept / creative idea', 'Brand alignment', 'Execution, review and refinement', 'Research and references', 'Visual aesthetics and design direction', 'Understanding the brief and objective', 'Tools and software selection', 'Timeline and deadline'], fields: [{ k: 'why', label: 'Why did you put them in this order?', multi: true, rows: 2 }, { k: 'change', label: 'Would your order change depending on the project? How?', multi: true, rows: 2 }, { k: 'breaker', label: 'What is the one thing that can make or break a design?', max: 200 }] },

    { id: 'V1', sec: 'V', t: 90, prompt: 'Name 3 brands you think have a really good visual identity. Why?', fields: [{ k: 'b1', label: 'Brand 01, and why', multi: true, rows: 2 }, { k: 'b2', label: 'Brand 02, and why', multi: true, rows: 2 }, { k: 'b3', label: 'Brand 03, and why', multi: true, rows: 2 }] },
    { id: 'V2', sec: 'V', t: 90, prompt: 'I give you a reference and ask you to create something similar. How would you make it your own?', fields: [{ k: 'text', multi: true, rows: 6, placeholder: 'Type it out. First instinct.' }] },
    { id: 'T7', sec: 'V', t: 40, prompt: 'A billboard on a busy road. People get three seconds from a moving auto. Which one goes up?', ab: ['/taste/v6c2.jpg', '/taste/s9w4.jpg', '/taste/x1d8.jpg', '/taste/l3k5.jpg'], wide: true, fields: [{ k: 'reason', label: 'Why, in one line', max: 160 }] },
    { id: 'T5', sec: 'V', t: 40, prompt: 'The brief says: "Premium, quiet, gift-worthy candles." Which grid fits it?', ab: ['/taste/m8v2.jpg', '/taste/t4g9.jpg', '/taste/e7b2.jpg', '/taste/j9q6.jpg'], fields: [{ k: 'reason', label: 'Why, in one line', max: 160 }] },

    { id: 'M1', sec: 'M', t: 90, prompt: 'You have 5 creatives to deliver by end of day. How would you plan your workflow without compromising quality?', fields: [{ k: 'text', multi: true, rows: 6, placeholder: 'Type it out. First instinct.' }] },
    { id: 'M2', sec: 'M', t: 90, prompt: "You're given a brief for a social media campaign, but the client hasn't shared any visual references. What would you do before starting?", fields: [{ k: 'text', multi: true, rows: 6, placeholder: 'Type it out. First instinct.' }] },
    { id: 'M3', sec: 'M', t: 75, prompt: "You have an idea that looks visually great, but it doesn't align with the brand guidelines. What would you do?", fields: [{ k: 'text', multi: true, rows: 5, placeholder: 'Type it out. First instinct.' }] },

    { id: 'I1', sec: 'I', t: 150, prompt: "You need to create a visual of a futuristic city that doesn't exist. How would you go about creating it using AI?", fields: [{ k: 'tools', label: 'Which tools would you use?', max: 200 }, { k: 'prompt', label: 'Write the prompt you would give it', multi: true, rows: 3 }, { k: 'control', label: 'How would you control the composition, the lighting and the style?', multi: true, rows: 3 }] },
    { id: 'I2', sec: 'I', t: 75, prompt: "You've spent 20 minutes generating images, but none of them match your vision. What would you do next?", fields: [{ k: 'text', multi: true, rows: 5, placeholder: 'Type it out. First instinct.' }] },
    { id: 'I3', sec: 'I', t: 105, prompt: 'You need to create 10 creatives for the same campaign. All of them should have a consistent visual style but different concepts. How would you use AI to achieve this?', fields: [{ k: 'text', multi: true, rows: 6, placeholder: 'Type it out. First instinct.' }] },

    { id: 'S1', sec: 'S', t: 75, prompt: 'The reference looks great, but it is difficult to recreate. What will you do?', fields: [{ k: 'text', multi: true, rows: 5, placeholder: 'Type it out. First instinct.' }] },
    { id: 'S2', sec: 'S', t: 75, prompt: 'Two projects have the same deadline. What will you do?', fields: [{ k: 'text', multi: true, rows: 5, placeholder: 'Type it out. First instinct.' }] },
    { id: 'S3', sec: 'S', t: 75, prompt: 'You have no reference and a vague brief. What will you do?', fields: [{ k: 'text', multi: true, rows: 5, placeholder: 'Type it out. First instinct.' }] }
  ]
};
