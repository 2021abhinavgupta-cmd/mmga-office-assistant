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

