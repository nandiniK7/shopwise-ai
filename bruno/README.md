# Bruno collection

Open this folder in [Bruno](https://www.usebruno.com/) (free, offline), select the
`local` environment, and set the secret `password` variable (10+ characters) in the
environment editor. Secret variables are kept on your machine, not in these files.

Run in order: Health → Register → Login → Me → Refresh → Logout.
Login and Refresh store the access token in a runtime variable; Bruno's cookie jar
keeps the `sw_refresh` cookie. Refresh and Logout send the `Origin` header the API
requires for cookie-authenticated endpoints.
