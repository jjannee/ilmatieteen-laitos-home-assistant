# Ilmatieteen laitos sää

Epävirallinen Home Assistant -integraatio, joka tuo Ilmatieteen laitoksen avoimen datan
sääennusteen ja havainnot Home Assistantiin.

> Tämä ei ole Ilmatieteen laitoksen virallinen tuote. Data: Ilmatieteen laitos, avoin data,
> [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Integraation kuvake on
> integraatiota varten tehty, eikä se ole Ilmatieteen laitoksen logo.

## Mitä integraatio tekee

- **Ennuste** on meteorologin muokkaama virallinen ennuste
  (`fmi::forecast::edited::weather::scandinavia`), sama jota fmi.fi ja Ilmatieteen laitoksen
  sovellus käyttävät. Ensimmäiset tunnit tulevat nowcastista, joka päivittyy tiheästi.
  Integraatio hakee sen 15 minuutin välein.
- **Sääentiteetti**: tunti- ja päiväennuste noin 9 vuorokaudeksi. Mukana sateen
  todennäköisyys, puuskat, tuntuu kuin -lämpötila ja kastepiste.
- **Sensorit ennusteen nykyhetkestä**: lämpötila, tuntuu kuin, kastepiste, kosteus,
  ilmanpaine, tuuli, puuskat, pilvisyys, sateen intensiteetti, **vesisade**, **räntäsade** ja
  **lumisade** (mm/h), sateen olomuoto, sateen ja ukkosen todennäköisyys, halla, sääkuvaus sekä
  sademäärä seuraavien 3, 6, 12 ja 24 tunnin aikana.
- **Havainnot** valitulta havaintoasemalta: lämpötila, kosteus, kastepiste, paine, tuuli,
  sateen intensiteetti, tunnin sademäärä, lumensyvyys, näkyvyys, pilvisyys ja havaittu sää.
- **Salamat**: määrä, lähimmän etäisyys ja viimeisimmän aika valitun säteen sisällä
  viimeisen tunnin ajalta.
- **Merivedenkorkeus** (teoreettinen keskivesi ja N2000) sekä 48 tunnin ennuste.

### Katkot

Jos haku epäonnistuu esimerkiksi verkkokatkon tai rajapinnan häiriön takia, entiteetit
näyttävät edellisen onnistuneen haun tietoja. Ennustetta ja merivedenkorkeutta käytetään
enintään 2 tuntia, havaintoja tunnin ja salamatietoja 15 minuuttia. Vasta sen jälkeen
entiteetit muuttuvat tilaan `unavailable`. Katkon alku ja loppu kirjataan lokiin.

### Vesi-, räntä- ja lumisade

Sademäärä (`Precipitation1h`) jaetaan sateen olomuodon (`PrecipitationForm`, kun sataa,
muuten `PotentialPrecipitationForm`) mukaan:

| Olomuoto | Vesisade | Räntäsade | Lumisade |
|---|---|---|---|
| tihku, vesi, jäätävä tihku/sade, rakeet | koko määrä | 0 | 0 |
| räntä | 0 | koko määrä | 0 |
| lumi, lumijyväset, jääjyväset | 0 | 0 | koko määrä |

Jos olomuotoa ei ole, se päätellään lämpötilasta: vähintään +1 °C vesisade, enintään −1 °C
lumisade ja siltä väliltä räntäsade. Koska jokainen tunti on kokonaan yhdessä sensorissa,
sarjat voi piirtää apexcharts-cardilla omina pylväinään ja omilla väreillään.

FMI:n `Precipitation1h` on edeltävän tunnin kertymä. Integraatio kohdistaa sen tunnin
alkuun, eli tunnin 12:00 arvo tarkoittaa sadetta klo 12–13, kuten Home Assistantin
ennusteissa yleensä.

### Ennuste attribuutteina

Sensoreissa `temperature`, `humidity`, `precipitation`, `rain`, `sleet`, `snow`, `precipitation_probability`
ja `sea_level` on `forecast`-attribuutti, jossa on seuraavat 48 tuntia
(lämpötilassa koko ennuste, noin 10 vrk) muodossa `{datetime, value}` (sadesensoreissa lisäksi `form`). Näin ennusteen voi piirtää
esimerkiksi apexcharts-cardilla ilman apusensoreita. Attribuuttia ei tallenneta
tietokantaan.

```yaml
- entity: sensor.fmi_snow
  type: column
  data_generator: |
    return entity.attributes.forecast
      .filter(f => f.value > 0)
      .map(f => [new Date(f.datetime).getTime(), f.value]);
```

## Asennus

1. Lisää tämä repo Home Assistantin Marketplaceen (HACS) custom-repositoriona,
   kategoriana **Integration**.
2. Asenna **Ilmatieteen laitos sää** ja käynnistä Home Assistant uudelleen.
3. *Asetukset → Laitteet ja palvelut → Lisää integraatio → Ilmatieteen laitos sää*.
   Sijainniksi ehdotetaan kodin koordinaatteja. Jos nimen jättää tyhjäksi, käytetään
   Ilmatieteen laitoksen paikannimeä. Lähin havaintoasema valitaan automaattisesti.
4. Havaintoaseman, salamasäteen ja merivesisensorin voi vaihtaa integraation asetuksista.

Entiteettien tunnisteet alkavat `fmi`:llä, esim. `weather.fmi`, `sensor.fmi_rain` ja
`sensor.fmi_obs_temperature`. Tuulisensorit näytetään oletuksena yksikössä m/s.
Sääentiteetin tuulen yksikön voi vaihtaa m/s:ksi entiteetin asetuksista, koska Home
Assistant käyttää sääentiteeteille järjestelmän oletusyksikköä (km/h).

## Ylläpito

- **Validate** (jokainen push ja joka maanantai): hassfest, HACS-tarkistus ja testit
  uusinta Home Assistantia vastaan. Ajastettuna ajetaan lisäksi `scripts/live_check.py`,
  joka tarkistaa Ilmatieteen laitoksen oikean rajapinnan (Helsingin koordinaateilla).
- **Dependabot** päivittää GitHub-actionit viikoittain. Pienet päivitykset yhdistetään
  automaattisesti, kun testit menevät läpi.
- **Release**: kun manifestin versio nousee, GitHub-release ja tagi luodaan automaattisesti.

## Kehitys

```bash
pip install pytest-homeassistant-custom-component
pytest
```

Testit käyttävät Ilmatieteen laitoksen rajapinnan todellisia vastauksia (`tests/fixtures`).
