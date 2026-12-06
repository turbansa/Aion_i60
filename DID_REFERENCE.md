# Справочник DID: границы сервиса 22 по ISO 14229-1

Справочник по диапазонам Data Identifier (DID) для сервиса `22` (ReadDataByIdentifier).
Источник — ISO 14229-1:2013 и ISO 14229-1:2020 (сверено по knowledge base py-uds; диапазоны в
обеих редакциях идентичны, отличия перечислены отдельно). Примеры «на i60» — из наших прогонов
OBDReader (см. BUS_CENSUS.md, TOPOLOGY.md, CONFIG_DIDS.md). Без VIN и серийников.

## Базовое правило: запрещённых DID не существует

DID — 16-битное число, теоретически `0000–FFFF` (65536 значений). Сервис `22` можно отправить
с любым DID — стандарт не запрещает. Блок отвечает одним из двух:

- `62 <DID> <данные>` — «есть такое, вот данные»;
- `7F 22 31` — requestOutOfRange: «такого DID у меня нет».

Поэтому «границы» — это не запреты, а **зоны распределения**: кто по стандарту вправе назначать
значения в каждой зоне. Пустой ответ на DID из легальной зоны означает лишь, что конкретный блок
его не реализует.

## Таблица зон (ISO 14229-1:2013 = :2020)

| Диапазон | Кому принадлежит | Примеры на i60 |
|---|---|---|
| `0000–00FF` | резерв ISO (ISOSAEReserved) | — |
| **`0100–A5FF`** | **зона производителя (OEM)** | **0100, 0101, 0102, 0111, 0116, 0120, 0140, 0200, 0201, 0310, 0306, 0406, 0B04, 0C04, 0E00–0E08, 1050–1057** |
| `A600–A7FF` | законодательное использование (reserved) | — |
| **`A800–ACFF`** | **зона производителя (OEM)** | **AE00–AE08, AE0B, AE0D, AE3A** (пробы) |
| `AD00–AFFF` | законодательное (reserved) | — |
| **`B000–B1FF`** | **зона производителя (OEM)** | **80A1–80A6** |
| `B200–BFFF` | законодательное (reserved) | — |
| **`C000–C2FF`** | **зона производителя (OEM)** | — |
| `C300–CEFF` | законодательное (reserved) | — |
| **`CF00–EFFF`** | **зона производителя (OEM)** | — |
| `F000–F00F` | networkConfigurationDataForTractorTrailer (тягачи) | — |
| **`F010–F0FF`** | **vehicleManufacturerSpecific (OEM)** | **F010, F013, F082, F086, F087** |
| `F100–F17F` | identificationOptionVehicleManufacturerSpecific (OEM ident) | **F100–F103, F10B, F10D, F110, F17F, F1B2** |
| **`F180–F19F`** | **стандартизованные ISO — расшифровка ниже** | **F186, F190, F195, F197, F199** (весь F180–F19F пройден) |
| `F1A0–F1EF` | identificationOptionVehicleManufacturerSpecific (OEM ident) | **F1B2** |
| `F1F0–F1FF` | identificationOptionSystemSupplierSpecific | — |
| `F200–F2FF` | periodicDataIdentifier (для сервиса 2A) | — |
| `F300–F3FF` | DynamicallyDefined (для сервиса 2C) | — |
| `F400–F5FF` | OBDDataIdentifier (SAE J1979-DA) | — |
| `F600–F6FF` | OBDMonitor (ISO 15031-5) | — |
| `F700–F7FF` | OBDDataIdentifier (SAE J1979-DA; в 2013 — OBDMonitor) | — |
| `F800–F8FF` | OBDInfoType (ISO 15031-5) | — |
| `F900–F9FF` | Tachograph (ISO 16844-7) | — |
| `FA00–FA0F` | AirbagDeployment (ISO 26021-2, активация пиропатронов EOL) | — |
| `FA10–FA12` | NumberOfEDRDevices / EDRIdentification / EDRDeviceAddressInformation | — |
| `FA13–FA18` | EDREntries | — |
| `FA19–FAFF` | SafetySystem | — |
| `FB00–FCFF` | законодательное (reserved) | — |
| **`FD00–FEFF`** | **зона системного поставщика** | **FD30, FD40, FD50, FD52, FD53, FD60–FD66, FD80–FD82, FDD3, FDE2** (пробы) |
| `FF00` | UDSVersion | — |
| `FF01` | резерв ISO 15765-5 (в 2013 — резерв ISO) | — |
| `FF02–FFFF` | резерв ISO (ISOSAEReserved) | — |

Примечание: `F082/F086/F087` числово лежат внутри окна `F010–F0FF` — это легальная OEM-зона.

## Стандартизованные DID F180–F19F (32 значения, каждый со смыслом из ISO)

| DID | Имя по ISO 14229-1:2020 | По-русски | На i60 |
|---|---|---|---|
| F180 | BootSoftwareIdentification | идентификатор загрузчика | пробы |
| F181 | ApplicationSoftwareIdentification | идентификатор приложения | пробы |
| F182 | ApplicationDataIdentification | идентификатор данных | пробы |
| F183 | BootSoftwareFingerprint | отпечаток последней прошивки загрузчика | пробы |
| F184 | ApplicationSoftwareFingerprint | отпечаток последней прошивки приложения | пробы |
| F185 | ApplicationDataFingerprint | отпечаток последней прошивки данных | пробы |
| F186 | ActiveDiagnosticSession | текущая диагностическая сессия | **живой** |
| F187 | vehicleManufacturerSparePartNumber | каталожный номер OEM | пробы |
| F188 | vehicleManufacturerECUSoftwareNumber | номер ПО от OEM | пробы |
| F189 | vehicleManufacturerECUSoftwareVersionNumber | версия ПО от OEM | пробы |
| F18A | systemSupplierIdentifier | поставщик системы | пробы |
| F18B | ECUManufacturingDate | дата изготовления ЭБУ | пробы |
| F18C | ECUSerialNumber | серийный номер ЭБУ | пробы |
| F18D | supportedFunctionalUnits | поддерживаемые функциональные единицы | пробы |
| F18E | vehicleManufacturerKitAssemblyPartNumber | номер комплект-сборки OEM | пробы |
| F18F | RegulationXSoftwareIdentificationNumbers (в 2013 — резерв) | регуляторные ID ПО | пробы |
| F190 | VIN | VIN-код | пробы |
| F191 | vehicleManufacturerECUHardwareNumber | номер железа от OEM | пробы |
| F192 | systemSupplierECUHardwareNumber | номер железа от поставщика | пробы |
| F193 | systemSupplierECUHardwareVersionNumber | версия железа от поставщика | пробы |
| F194 | systemSupplierECUSoftwareNumber | номер ПО от поставщика | пробы |
| F195 | systemSupplierECUSoftwareVersionNumber | версия ПО от поставщика | **живой** (ГУ) |
| F196 | exhaustRegulationOrTypeApprovalNumber | норма выхлопа / тип-одобрение | пробы |
| F197 | systemNameOrEngineType | имя блока (наши ASCII-имена) | **живой** |
| F198 | repairShopCodeOrTesterSerialNumber | код сервиса / серийник тестера с последней прошивки | пробы |
| F199 | programmingDate | дата последней прошивки блока | **живой** |
| F19A | calibrationRepairShopCodeOrCalibrationEquipmentSerialNumber | сервис калибровки | тишина |
| F19B | calibrationDate | дата калибровки | тишина |
| F19C | calibrationEquipmentSoftwareNumber | ПО калибровочного стенда | тишина |
| F19D | ECUInstallationDate | дата установки ЭБУ в машину | тишина |
| F19E | ODXFile | имя ODX-файла блока | тишина |
| F19F | Entity | entity для Secured Data Transmission | тишина |

Наблюдения с i60:

- `F199` у ГУ = `20260310` — это ISO programmingDate, дата прошивки (совпадает с датой сборки
  прошивки 2603). Формат внутри поля стандарт не диктует — только назначение.
- `F197` даёт ASCII-имя блока на всех отвечающих ЭБУ — это требование стандарта, а не изобретение GAC.
- `F19A–F19F` не отвечают ни на одном блоке — блоки их не реализуют; ISO не требует реализации всех 32.

## Отличия редакций 2013 и 2020

| DID/диапазон | 2013 | 2020 |
|---|---|---|
| `F18F` | ISOSAEReservedStandardized | RegulationXSoftwareIdentificationNumbers |
| `F600–F7FF` | OBDMonitor единым окном | F600–F6FF OBDMonitor + F700–F7FF OBDDataIdentifier |
| `FF01` | резерв ISO | резерв ISO 15765-5 (CAN Classical / CAN FD) |

## Практические границы «куда стучать 22»

- Рабочее пространство: **OEM-зоны + зона поставщика ≈ `0100–FEFF`**, минус legislative-окна
  `A600–A7FF`, `AD00–AFFF`, `B200–BFFF`, `C300–CEFF`, `FB00–FCFF` — там по стандарту должно быть тихо.
- `0000–00FF` и `FF00+` — резерв ISO, стучать бессмысленно.
- Полный перебор нереален (~65k DID × 27 блоков) — работаем **опросным листом, а не диапазоном**.
  Единственное осмысленное сканирование диапазоном — окно **`F000–F1FF` (512 DID)**.

### Ярусы скана окна F1FF → F000 (по убыванию)

| Ярус | Диапазон | DID | Что там | Оценка на 1 блок |
|---|---|---|---|---|
| 1 | F1FF → F1A0 | 96 | OEM ident (F1F0–F1FF supplier + F1EF–F1A0 OEM) | ~2 мин |
| 2 | F19F → F180 | 32 | ISO-стандарт — **пройден** (F199→F180) | готово |
| 3 | F17F → F100 | 128 | OEM ident — семейство emo.dex, данные подтверждены | ~2 мин |
| 4 | F0FF → F000 | 256 | OEM (там F010/F013) + тягачный резерв F000–F00F | ~4 мин |

Выбор покрытия (все 27 блоков / представители доменов / двухъярусный) — за владельцем;
варианты и время прогона фиксировались в сессии 07.12.2026.

### Ниже F000 — только точечно

Конфигураторы и OEM-блоки: `0100`, `0101`, `0102`, `0111`, `0116`, `0120` (ГУ, расшифровка в
CONFIG_DIDS.md), `AE0B`, `AE0D`, `80A1–80A6`, `0306/0406/0B04/0C04`. Зона поставщика
`FD00–FEFF` — пробники из каталога DID_EXT (`FD30`, `FD40`, `FD50`, `FD52`, `FD53`,
`FD60–FD66`, `FD80–FD82`, `FDD3`, `FDE2`). Границы зон (`EFFF`, `C2FF`, `B1FF`, `A5FF`) —
только как контрольные тычки.

## Связанные файлы

- [BUS_CENSUS.md](BUS_CENSUS.md) — перепись шины 700–7FF: 27 блоков, две конвенции адресации.
- [TOPOLOGY.md](TOPOLOGY.md) — топология доменов (+ схема TOPOLOGY.svg).
- [CONFIG_DIDS.md](CONFIG_DIDS.md) — раскладки конфиг-DID ГУ 0100/0101.
- OBDReader.html — кнопки «Опрос шины» (перебор 700–7FF) и DID Full (адресный опрос каталога).
