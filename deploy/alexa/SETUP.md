# Alexa (Lumina) setup checklist

Do these once. Everything else is already in the code.

1. **Console > Build > Interaction Model > JSON Editor**: paste `interaction-model.en-IN.json`
   (or `GET https://lumina.mmga.agency/api/alexa/interaction-model`), Save, Build.
2. **Build > Endpoint**: HTTPS, `https://lumina.mmga.agency/api/alexa`, certificate type
   "My development endpoint has a certificate from a trusted certificate authority".
3. **Build > Interfaces**: turn on **Alexa Presentation Language** (Echo Show screens).
4. **Build > Permissions**: turn on **Reminders** (spoken reminders on the Echo).
   (`skill.json` has the same settings if you use the ASK CLI.)
5. **Test** tab: set Skill testing to *Development*.
6. **Link yourself**: on WhatsApp send the bot `link my alexa`, then say
   "Alexa, ask Lumina code 1 2 3 4 5 6". For the office Echo link a leader (Vidit, Kshitij or Abhinav).
7. **First reminder**: say "Alexa, ask Lumina remind me to call Nupur at 4 pm". If Alexa says to
   allow reminders, open the Alexa app > More > Skills > Lumina > Settings and allow Reminders.

## Make it feel like Jarvis (routines, in the Alexa app)

Alexa app > More > Routines > + :

| When | Action: Custom > type |
|---|---|
| You say "Alexa, good morning" | `ask lumina to give me my dashboard` |
| You say "Alexa, what's up" | `ask lumina what is at risk` |
| You say "Alexa, wrap up" | `ask lumina what is pending` |
| Weekdays 9:30 AM, on the office Echo | `ask lumina for my dashboard` |

You can also say "Alexa, open Lumina": the first open each weekday reads your dashboard and the
session then stays open for follow-ups, so you don't need to say "Lumina" again until you say stop.

## Check it

`GET /api/companion/alexa-status?token=...` shows the last request, errors and who is linked.


## "I don't want to say Lumina every time"

Alexa only sends words to a custom skill after you name it. There is no setting that removes this
(skipping the name only exists for skills published in the Alexa Skill Store, and Alexa decides when
to use it). Three ways to say less:

1. **Say it once, then just talk.** "Alexa, open Lumina". After that the session stays open, so you
   can say "who is in the office", "mark Nupur's reel done", "check in Nupur" with no "Alexa" and no
   "Lumina" until you say "stop" or it goes quiet for about 8 seconds.
2. **Routines for the phrases you use all day.** Alexa app > More > Routines > +. "When": Voice, type
   the short phrase. "Action": Custom, type the full command. Examples:

   | You say: "Alexa, ..." | Custom action to type |
   |---|---|
   | good morning | ask lumina to give me my dashboard |
   | who is in | ask lumina who has logged in today |
   | who is absent | ask lumina who hasn't logged in |
   | what's at risk | ask lumina what is at risk |
   | what needs approval | ask lumina what needs approval |
   | check in | ask lumina check me in |
   | wrap up | ask lumina what is pending |
   | group summary | ask lumina summarise the group today |

   Make the routines on the office Echo (choose it under "From device").
3. **Say it the long way**, with any of these openers: what, who, how, show me, tell me, give me,
   check in / out, mark, add, remind, approve, assign, move, status, or a team member's name
   ("Nupur's tasks").
