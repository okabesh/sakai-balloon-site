# 飛ぶ予報｜おおさか堺バルーン

An unofficial, experimental operating outlook for Osaka Sakai Balloon. A
set of logistic-regression models displays the relative "飛ぶ期待度" as 高め,
中程度, or 低め from ECMWF IFS forecasts. It is not an official decision or
calibrated probability.

## Local preview

Run a static server from the repository root:

```powershell
python -m http.server 8000
```

Open `http://localhost:8000/`.

## GitHub Pages

In the repository settings, enable GitHub Pages and select **GitHub Actions**
as the build and deployment source. The `Publish balloon website` workflow
captures a current ECMWF IFS single run every six hours and deploys the page.

The workflow stores only the latest public forecast and the exported model
parameters in this repository. It does not include training labels, historical
operation data, or model evaluation datasets.

The daily schedule also creates a 14-day forecast JPEG and publishes it to
Instagram at 03:00 JST. See [Instagram automation](docs/instagram_automation.md)
for Meta API requirements and GitHub Secrets setup.

## Data and limitations

- Weather data: [Open-Meteo](https://open-meteo.com/), licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Separate models cover nominal 1–14 day leads. The model whose training lead
  is closest to the current forecast lead is selected; ties select the shorter lead.
  Leads without a matching model are shown as unavailable.
- Time-series validation used only 00 UTC runs. Applying the models to runs
  initialized at other hours has not been validated. For example, the 13-day
  model missed 75.0% of cancellations in its backtest.
- The model scores are not calibrated probabilities. Training labels include
  operation assumptions from a booking calendar.
- The forecast wind fields are 10 m proxies and do not represent the operator's
  30 m operating criteria. Wind and gust values shown on the site are daily
  maxima converted from km/h to m/s, not current observations.
- The calendar and Instagram cover tomorrow through 14 days ahead in Japan
  time. Today is left to the official operating information. The 14th day may
  not yet be available; missing days are marked as unavailable, not cancelled.
  A retry and official link remain available if data cannot be loaded.
- Always check the [official site](https://osaka-balloon.jp/) for operating
  status and reservations.

## Funnel event hooks

Google Analytics 4 (`G-JT5KG0WJR9`) loads only after explicit analytics
consent. The choice is stored in local storage and can be changed from the
footer. A `page_view` before consent is not recorded; one is sent when consent
is granted or on later visits with saved consent. Custom events are
`forecast_date_selected`, `forecast_date_viewed`, `official_site_click`, and
`official_status_click`. A forecast card view is counted after at least half
of the card remains visible for one second. Custom event parameters include
the selected date and lead days, not names or contact details. Google may also
process technical data according to its privacy policy.
