# Sakai Balloon Operation Outlook

An unofficial, experimental operating outlook for Osaka Sakai Balloon. A
logistic-regression model estimates "operation-leaning" or
"cancellation-leaning" from ECMWF IFS forecasts. It is not an official decision.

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

## Data and limitations

- Weather data: [Open-Meteo](https://open-meteo.com/), licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- The displayed estimate uses a fixed-threshold logistic-regression model
  trained on 362 archived ECMWF IFS forecasts from a nominal 14-day lead.
- Its 14-day time-series backtest accuracy was 63.0%, below the 74.0%
  cancellation-prevalence baseline. It mislabeled 68.1% of cancellations as
  operation-leaning and 26.1% of operated days as cancellation-leaning.
- Only the 14-day lead was validated; other lead times are experimental. The
  model score is not calibrated, so the page does not display it as a
  probability. Training labels include operation assumptions from a booking
  calendar.
- The forecast wind fields are 10 m proxies and do not represent the operator's
  30 m operating criteria.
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
