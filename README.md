# Sakai Balloon Outlook

An unofficial, experimental weather outlook for Osaka Sakai Balloon. The page
shows a simple weather-based reference, not an operating probability or an
official decision.

## Local preview

Run a static server from the repository root:

```powershell
python -m http.server 8000
```

Open `http://localhost:8000/`.

## GitHub Pages

In the repository settings, enable GitHub Pages and select **GitHub Actions**
as the build and deployment source. The `Publish balloon website` workflow
captures a current Open-Meteo forecast every six hours and deploys the page.

The workflow stores only the latest public forecast in this repository. It
does not include training labels, historical operation data, or model
evaluation datasets.

## Data and limitations

- Weather data: [Open-Meteo](https://open-meteo.com/), licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Forecast winds are 10 m proxy values and do not represent the operator's
  30 m operating criteria.
- The displayed caution indicator uses a simple rain/gust rule. It is not a
  calibrated or validated operation prediction.
- Always check the [official site](https://osaka-balloon.jp/) for operating
  status and reservations.

## Funnel event hooks

The page pushes `site_visit`, `forecast_date_selected`,
`forecast_date_viewed`, `official_site_click`, and `official_status_click`
events to `window.dataLayer` only after explicit analytics consent. Google Tag
Manager (`GTM-WFSK3WJ5`) is loaded only after consent, and the choice is stored
in local storage. A visit before consent is not recorded; a visit is recorded
when the visitor consents or on later visits with saved consent. A forecast
card view is counted after at least half of the card remains visible for one
second. GA4 event tags and their destination must be configured in the GTM
container; verify that configuration before treating events as analytics data.
Event parameters include the selected date and lead days, not names or contact
details. Google may also process technical data according to its privacy
policy.
