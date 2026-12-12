# AI Business Autopilot

Arabic-first lead CRM and website-opportunity tracker.

## Run locally
`pip install -r requirements.txt` then `uvicorn app:app --reload`.

## Tests
`python -m unittest discover -s tests -v`

## Deploy
Connect this repository to Render and create a Blueprint from `render.yaml`. Free services may sleep and their filesystem is ephemeral; SQLite data can be lost on restart. Configure persistent storage or Supabase before storing real customer records.

## Limitations
This MVP does not crawl websites, send outreach, charge customers, or run autonomous AI. It scores operator-entered facts only. A ChatGPT TinyFish connector is not a deploy-time API credential.