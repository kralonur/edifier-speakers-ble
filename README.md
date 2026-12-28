# Edifier BLE for Home Assistant

Control an [Edifier](https://www.edifier.com/) **M60 or M90** locally from
Home Assistant over Bluetooth Low Energy (BLE). This unofficial integration
needs no account, cloud service or Edifier app. It does not stream audio.

[Install](#install) · [Compare controls](#speaker-controls) · [Troubleshooting](#troubleshooting) · [M60 protocol](docs/edifier-m60-ble.md) · [M90 protocol](docs/edifier-m90-ble.md)

## Main features

- **Volume and input:** Adjust the volume or switch between Bluetooth, USB
  and AUX. The M90 also supports HDMI and optical input.
- **Equalizer:** Choose a preset or tune individual bands (six on the M60,
  nine on the M90).
- **Model-specific controls:** Adjust the M60's smart light timeout or the
  M90's Sub Out level.
- **Automations:** Use the **Online** sensor to [get an offline alert](#get-notified-when-a-speaker-goes-offline).

## Check your setup

- **Home Assistant 2026.9.0 or newer** with the built-in
  [Bluetooth integration](https://www.home-assistant.io/integrations/bluetooth/).
- **A connectable Bluetooth adapter or ESPHome Bluetooth proxy** in range.
  A scanner that can only listen for advertisements is not enough.
- **An awake M60 or M90.** Close the Edifier app to free the speaker's one
  BLE control connection. Home Assistant doesn't need Classic Bluetooth pairing.

This is an early release. The [M60 hardware tests](docs/edifier-m60-ble.md#observed-state-and-test-history)
used a Linux PC and firmware 2.4.1. They do not verify M60 reads or writes
through Home Assistant. See [what was tested on the M90](docs/edifier-m90-ble.md#observed-state-and-test-history)
before relying on a particular control.

## Install

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=kralonur&repository=edifier-speakers-ble&category=integration)

**HACS:** Use the button above or add this project as a
[custom repository](https://www.hacs.xyz/docs/faq/custom_repositories/):

1. In HACS, open the three-dot menu and choose **Custom repositories**.
2. Enter `https://github.com/kralonur/edifier-speakers-ble`, select
   **Integration** and choose **Add**.
3. Open **Edifier BLE** in HACS and choose **Download**.

**Manual install:** Download **Source code (zip)** from the
[latest release](https://github.com/kralonur/edifier-speakers-ble/releases/latest).
Extract it and copy the `edifier_ble` folder from `custom_components/` into
the `custom_components/` directory next to your `configuration.yaml`. Create
that directory if needed. Check that the resulting path is
`custom_components/edifier_ble/manifest.json`.

**Restart Home Assistant** after either installation method.

## Connect your speaker

1. Open **Settings → Devices & services**. Select the discovered Edifier
   speaker. If there's no suggestion, choose **Add integration → Edifier BLE**
   and pick your device from **Discovered speaker**.
2. Confirm **Add Edifier BLE speaker?** Home Assistant connects to check
   the model before adding it. The M60 may advertise without a name, so
   check the displayed Bluetooth address if several speakers appear.
3. Open **Edifier M60** or **Edifier M90** on the integration page. Wait
   for **Online** to show **Connected** and compare **Source** with the
   input selected on your speaker.

**Online** reports whether the last update succeeded. After a failed read,
settings can still show their last known values. Check **Online** and the
last update time before using those values in an automation.

## Speaker controls

| Control | M60 | M90 |
| --- | --- | --- |
| Volume | 0–16 | 0–50 |
| Source | Bluetooth, USB, AUX | Bluetooth, USB, HDMI, Optical, AUX |
| EQ gain | 6 bands | 9 bands |
| Codec | LDAC preference | HD codec preference |
| Extras | Smart light timeout and sensitivity | Sub Out, multipoint, power save, 15-minute shutdown timer |

Both models also expose the Bluetooth connection prompt tone, speaker and
EQ profile names, firmware, Classic Bluetooth address, audio status and
Bluetooth transport status. Changing a stored name does not rename the
device in Home Assistant.

**Before changing settings**, record the current value. Switching inputs,
renaming the speaker or changing codec preferences can interrupt playback
or disconnect Bluetooth. You may need to reconnect manually.

- **EQ:** Select **Customized** on the M60 or **Custom** on the M90 before
  editing a band. An unnamed profile shows a blank name; the bands still
  work. Enter a nonempty name to rename it. M60 labels show nominal
  frequencies. Gain edits preserve the stored frequency, filter and Q.
- **Playback:** **Play**, **Pause**, **Next track** and **Previous track**
  send AVRCP commands to the audio source without an acknowledgement.
  There is no `media_player` entity, playback state or track metadata.
  A host player responded on M60; this is unverified on M90.
- **M90 Sub Out:** Choose Low, Medium or High. There is
  [no known crossover or high-pass filter control](https://github.com/kralonur/edifier-speakers-ble/issues/2).
- **Audio status:** This is an app display code, not the negotiated codec.
  The M90's **HD codec preference (experimental)** has only been tested
  by writing back the existing value, not by changing modes.
- **Disconnecting:** Use **Force disconnect** to release just the control
  link. The M60's **Disconnect Bluetooth audio** can drop both links.
  The M90 has a separate **Power off speaker** button.

## Get notified when a speaker goes offline

In a new Home Assistant automation, choose **Edit in YAML** and replace
`binary_sensor.edifier_m90_online` with your speaker's **Online** entity ID.
This creates a notification in Home Assistant after ten minutes offline.
Standby can trigger it too.

```yaml
alias: Notify when the Edifier speaker is offline
triggers:
  - trigger: state
    entity_id: binary_sensor.edifier_m90_online
    to: "off"
    for: "00:10:00"
actions:
  - action: persistent_notification.create
    data:
      title: "Edifier speaker offline"
      message: "Home Assistant has not reached the speaker for ten minutes."
```

## Troubleshooting

### The speaker is missing or setup fails

Wake the speaker, close the Edifier app and retry. Home Assistant looks for
connectable advertisements with an Edifier name or a ConneX service UUID.
It checks the model over GATT, not from the name alone.

On one [M60 with firmware 2.4.1](docs/edifier-m60-ble.md#observed-ble-availability),
four idle connections exposed no GATT services. An idle connection took
about 30 seconds. The same PC could read the speaker while a phone was
playing music. Try starting playback and retry setup.

### Online is off but the volume still has a value

After a restart, Home Assistant creates the entities for a configured
speaker before the first background read finishes. If the speaker sleeps,
the entities stay visible. Wake it and press **Force connect** for a fresh
read. **Force disconnect** releases the control link afterward.

With polling enabled, Home Assistant normally reads every two minutes.
Without an open link or a visible advertisement, it skips the connection
attempt and reads once when the speaker advertises again. Failed reads
double the interval up to 30 minutes. A successful read resets it.

After 24 hours of failed polls, Home Assistant raises a repair. It clears
when the speaker answers or you remove its entry. If the speaker's BLE
address changed after a reset or re-pairing, add it again.

### The Edifier app cannot connect

The speaker accepts one BLE control connection at a time. Home Assistant
normally holds it for one minute after the last command. **Force connect**
keeps it open. Press **Force disconnect** to release it immediately.

To stop automatic polling, enable Advanced Mode in your profile, then open
**Settings → Devices & services → Edifier BLE → System options** and turn
off **Enable polling for changes**. The equivalent WebSocket option is
`"pref_disable_polling": true` in `config_entries/update`. This also stops
polling-based repairs.

The optional **Bluetooth control link** sensor shows when Home Assistant
holds the connection between commands. It is disabled by default; enable
it in the entity's settings if you want to monitor the link.

### Report a problem

Under **Settings → Devices & services → Edifier BLE**, open the entry's
three-dot menu and choose **Download diagnostics**. The report includes
model, firmware, link and polling state, the last update result and the last
snapshot. It redacts Bluetooth addresses and custom names, including in error
text. Review it before [opening an issue](https://github.com/kralonur/edifier-speakers-ble/issues).
Include the input, firmware and steps to reproduce the problem.

## Protocol references

Use the reference for your exact model. The speakers share some opcodes
and characteristic UUIDs, but their service UUIDs, input groups, EQ records
and codec commands differ.

- [M60 BLE protocol](docs/edifier-m60-ble.md): firmware 2.4.1, including
  [advertising behavior](docs/edifier-m60-ble.md#observed-ble-availability)
  and [six-band EQ](docs/edifier-m60-ble.md#custom-eq).
- [M90 BLE protocol](docs/edifier-m90-ble.md): firmware 2.5.1, including
  [Sub Out](docs/edifier-m90-ble.md#lighting-and-output) and
  [nine-band EQ](docs/edifier-m90-ble.md#custom-eq).

### How to read a volume response

The integration checks a volume change by reading the value back. The
acknowledgement alone does not show that the speaker applied the change.

```mermaid
sequenceDiagram
    participant HA as Edifier BLE
    participant S as Speaker
    HA->>S: Set volume (0x67)
    S-->>HA: Acknowledge
    HA->>S: Read volume (0x66)
    S-->>HA: Maximum, current
```

The two response bytes are hexadecimal, maximum first. For example,
[`32 08` on an M90](docs/edifier-m90-ble.md#volume) means **8 out of 50**.
The [M60 maximum](docs/edifier-m60-ble.md#volume) is `10`, or **16** in
decimal. These are volume steps, not decibels.

### Scope and safety

The references distinguish hardware observations from EDIFIER ConneX
Android app mappings and unanswered commands. Firmware can differ.
Neither tested speaker reported the app's 192 kHz code (`09`) for audio
status (`0x68`).

A stored EQ frequency does not prove an audible change.
[@oidsaasd's M60 measurements](https://github.com/kralonur/edifier-speakers-ble/issues/1)
confirmed that the speaker retained alternate frequencies, but the acoustic
result was inconclusive. Reset, OTA updates and pairing management are
outside the tested scope. Restore original settings after testing.

## Remove the integration

Remove the speaker entry under **Settings → Devices & services → Edifier BLE**.
Remove the integration in HACS or delete the manually installed
`custom_components/edifier_ble` directory, then restart Home Assistant.
This does not reset the speaker.

## Development

Run the protocol tests with mocked BLE from the repository root:

```sh
python -m unittest discover -s tests -v
```

Tests that require Home Assistant are skipped if it is not installed. The
[CI workflow](.github/workflows/tests.yaml) runs the full suite, strict
type checking and a 95% coverage gate in a Home Assistant container.
HACS and Hassfest validate the integration separately.

<details>
<summary>Run type and coverage checks inside the Home Assistant container</summary>

With the repository mounted as the working directory and `mypy` and
`coverage` installed:

```sh
PYTHONPATH=$PWD:/usr/src/homeassistant python3 -m mypy
PYTHONPATH=$PWD python3 -m coverage run --branch --source=custom_components/edifier_ble -m unittest discover -s tests
python3 -m coverage report --fail-under=95
```

</details>

<details>
<summary>Publish a release or correct its notes</summary>

## Publishing a release

Update the `version` in [manifest.json](custom_components/edifier_ble/manifest.json)
and add [`release-notes/<tag>.md`](release-notes/) in the same PR. Use `v` plus
the exact integration version, for example `v0.1.4.md` or `v0.1.4b1.md`. Do not
use the minimum Home Assistant version from `hacs.json`.

Use plain English, explain upgrade steps, and credit contributors beside the
change with `@username` and a link. Reports, testing and suggestions can count
without a merged PR. Verify claims before tagging and leave downloads in Assets.

The [notes check](.github/workflows/check-release-notes.yml) runs on version
and notes PRs and again on the tag. Use a nonempty file under 10,000 characters,
replace all template placeholders, and finish with a full changelog link ending
in `...<tag>` (or `/commits/<tag>` for the first release). Missing or invalid
notes block publication. The title is the exact tag; there is no generated
fallback.

After the PR merges into `main`, tag the reviewed commit and push the tag.
The [release workflow](.github/workflows/release.yml) waits for HACS, Hassfest,
the pinned Home Assistant test job and the validated notes from that commit.
The latest Home Assistant job remains advisory. HACS uses the tagged source;
there is no separate binary or ZIP upload. Only plain `vX.Y.Z` tags publish
as stable releases. Suffixed versions are prereleases.

To correct a published description, edit its existing file in a PR. On
`main`, the [sync workflow](.github/workflows/release-notes.yml) updates only
the matching release body. Adding, renaming or removing a file does not change
a release. If someone edited the text on GitHub, first merge the live text
unchanged, then merge your correction separately. Do not retag or rebuild.

</details>

## Branding

The integration ships the Edifier wordmark and dark variants unmodified
from the Home Assistant [brands repository](https://github.com/home-assistant/brands/tree/master/core_integrations/edifier_infrared).
Edifier and its logo are trademarks of Edifier. This community integration
is not affiliated with or endorsed by Edifier.

## License

[MIT](LICENSE)
