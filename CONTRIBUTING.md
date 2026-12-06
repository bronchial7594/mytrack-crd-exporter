# Contributing

Bug reports, fixes, documentation, translations and support for additional My Track versions are welcome. You can contribute in English or German.

**Deutsch:** Beiträge und Fehlermeldungen sind auch auf Deutsch willkommen. Die [Entwicklerdokumentation](docs/DEVELOPMENT.md) erklärt den Code; mit den [künstlichen Beispieldaten](examples/README.md) kannst du Änderungen ohne private Touren nachvollziehen.

The project is available under the [MIT license](LICENSE). You can inspect, modify, reuse and redistribute the code under those terms. The release ZIP includes the source, tests, documentation and demo generator.

## Getting started

Run the project directly from a checkout or the extracted release ZIP with Python **3.10+**. The three application modules remain together in the project root. An editable package installation is also available for development, but is not required to run the scripts.

- [Development guide](docs/DEVELOPMENT.md): environment setup, tests, architecture and where to make changes.
- [Synthetic examples](examples/README.md) and [demo generator](examples/generate_demo.py): reproduce behavior without a personal backup.
- [CRD format](docs/FORMAT.md): the known backup structure and database relationships.
- [Compatibility](docs/COMPATIBILITY.md): supported scope and what has actually been checked.

## Reporting a problem

Open an [issue](https://github.com/bronchial7594/mytrack-crd-exporter/issues) with the exporter version, My Track version if known, operating system, Python version, steps to reproduce, and expected versus actual behavior. A short error excerpt or a synthetic example is usually more useful than a full export.

Do not post personal CRD/SQLite backups, GPX/KMZ tracks, photos, exported reports, APKs or decompiled app files. Logs can contain real paths, track names and coordinates. Remove those details before sharing an excerpt. Prefer a small generated fixture that preserves the failing structure while using entirely invented content.

## Sending a change

A focused pull request is enough: explain the problem, what changes for users and how you checked it. For a parsing or export fix, add a small synthetic regression case to the relevant existing test suite. Documentation-only changes do not need new tests.

Keep the converter offline and preserve original files. Treat missing values as missing, and record assumptions about photo times or inferred locations. Changes to format support should update the relevant documentation and describe the supporting evidence. If you test an import in a real app, include its version and what you checked; XML structure checks alone do not establish device compatibility.

Large changes can start with an issue to compare approaches, but there is no need to ask permission for a small fix. Clear explanations and reproducible behavior matter more than a particular pull-request template.
