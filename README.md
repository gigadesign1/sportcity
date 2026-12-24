# SportCity

Home Assistant integration for members of the Dutch gym chain SportCity.

- **Bookings in the right calendar.** The SportCity app writes your bookings to
  your phone's default calendar, without an address. This integration moves them
  to the calendar you choose and fills in the club.
- **Classes canceled by SportCity** are removed from your calendar.
- **Widget** with your upcoming bookings and the class list per club.
- **Automation triggers**, for example for a push notification when a full class
  has a free spot.

It does not book or cancel classes and does not need your SportCity login.

> Unofficial. It uses the same public class data as the SportCity app, which can
> change or stop at any time. Not affiliated with SportCity.

## Installation

1. Install and set up
   [Calendar Sync](https://github.com/gigadesign1/calendar_sync) first.
2. In HACS, open the **three-dot menu -> Custom repositories**, add
   `https://github.com/gigadesign1/sportcity` with category **Integration** and
   install **SportCity**. Or copy `custom_components/sportcity` to
   `config/custom_components/`.
3. Restart Home Assistant.
4. Go to **Settings -> Devices & Services -> Add Integration -> SportCity** and
   choose the calendar the app writes to, the calendar where bookings belong,
   and your clubs.

## What happens to calendar items

Only items with the SportCity app's own class link are touched.

| Situation | What happens |
| --- | --- |
| New booking | Copied to the right calendar with the club, then the original is removed |
| Booking already there, without a location | The club is filled in |
| Class canceled by SportCity | Trigger, and the item is removed |
| Class no longer in the schedule | Trigger only, the item stays |
| Class at a club you did not choose | Nothing |
| You cancel in the app yourself | Nothing, remove the item yourself |

The address is copied from your most recent item for the same club, including the
map pin. For a club you never used before, only its name is filled in. Correct
that once and later bookings follow.

## Widget

Add a card of the type `custom:sportcity-card`. It loads by itself.

- **Boekingen** shows your next two classes. **Toon alles** shows the rest.
- **Lessen** opens with **Voor jou**: classes in the coming 13 days, at any of your
  clubs, that are not full and fit your calendars. At most four per day: classes
  you did before (marked with a star) and your usual times come first. By default
  30 minutes stay free before and after a class; you can change that in the
  settings. Tap a date to jump to it. Choose a club to see all its classes per day. Tap the bell on a full class to
  be told when a spot opens. Classes at the same time as an appointment in your
  calendars are shown small and light. All-day events and events marked as free
  don't count. Choose which calendars count in the integration's settings.

| Option | Default | Description |
| --- | --- | --- |
| `entity` | found by itself | The "next class" sensor |
| `max` | 2 | How many bookings to show before **Toon alles** |

## Automations

In the automation editor choose **Device -> SportCity**:

- a spot opened in a class you watch
- SportCity canceled a class you booked
- a class you booked is no longer in the schedule
- a new booking was put in your calendar

Available in `trigger.event.data`: `type`, `class_id`, `name`, `start`, `day`,
`time`, `venue`, `spots`, `link`. The integration never sends messages itself.

Two examples to paste under **Edit in YAML**. Replace the notify action, speaker
and voice with your own.

```yaml
alias: SportCity push notification
mode: queued
triggers:
  - trigger: event
    event_type: sportcity_event
    event_data:
      type: spot_opened
  - trigger: event
    event_type: sportcity_event
    event_data:
      type: class_canceled
  - trigger: event
    event_type: sportcity_event
    event_data:
      type: class_missing
actions:
  - variables:
      les: "{{ trigger.event.data }}"
      titel: >-
        {{ {'spot_opened': 'Plek vrij', 'class_canceled': 'Les geannuleerd',
            'class_missing': 'Les niet meer in het rooster'}[les.type] }}
  - action: notify.mobile_app_your_phone
    data:
      title: "{{ titel }}: {{ les.name }}"
      message: "{{ les.day | capitalize }} om {{ les.time }}, {{ les.venue }}"
      data:
        url: "{{ les.link }}"
```

```yaml
alias: SportCity spoken message
initial_state: false
triggers:
  - trigger: event
    event_type: sportcity_event
    event_data:
      type: class_canceled
actions:
  - action: tts.speak
    target:
      entity_id: tts.your_voice
    data:
      media_player_entity_id: media_player.your_speaker
      message: >-
        De les {{ trigger.event.data.name }} van {{ trigger.event.data.day }} om
        {{ trigger.event.data.time }} is geannuleerd door SportCity.
```
