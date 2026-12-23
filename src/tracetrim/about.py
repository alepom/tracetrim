"""Project and author data: one source for the report, the package and, later,
CITATION.cff and the Zenodo records.

Identifiers stay None until they exist, and None is never shown. The DOIs
below are published on Zenodo and resolve.
"""
NAME = "tracetrim"
VERSION = "1.9.0"
DESCRIPTION = "Learn which fields of tool outputs an agent visibly reuses, from its traces, and trim the rest."

AUTHOR = "Alessio Pomaro"
AUTHOR_ROLE = "Independent Researcher"
ORCID = "0009-0008-6975-996X"
WEBSITE = "https://www.alessiopomaro.it/"

REPOSITORY = "https://github.com/alepom/tracetrim"
PAPER_DOI = "10.5281/zenodo.25571590"            # version 7; version 6: 10.5281/zenodo.25139461; version 5: 10.5281/zenodo.24741467; version 4: 10.5281/zenodo.24516537; version 3: 10.5281/zenodo.24446740; version 2: 10.5281/zenodo.24189959; version 1: 10.5281/zenodo.23953934
SOFTWARE_DOI = "10.5281/zenodo.25571627"         # 1.9.0; 1.8.1: 10.5281/zenodo.25139560 (1.7.0 and 1.8.0 are not archived); 1.6.1: 10.5281/zenodo.24741509 (1.6.0 is not archived); 1.5.0: 10.5281/zenodo.24516562; 1.4.0: 10.5281/zenodo.24446750; 1.3.1: 10.5281/zenodo.24406362 (1.1.1 to 1.3.0 are not archived); 1.1.0: 10.5281/zenodo.24263018; 1.0.0: 10.5281/zenodo.24190053; 0.3.4: 10.5281/zenodo.23954125
LICENSE = "MIT"


def as_dict() -> dict:
    return {k.lower(): v for k, v in globals().items() if k.isupper() and v is not None}
