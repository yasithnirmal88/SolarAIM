"""FusionSolar 5-minute xlsx report loader.

``headers.py`` and ``xlsx.py`` are verbatim copies of
``mock-fusionsolar/mock_fusionsolar/loader`` (only the import path differs), so
the simulator reads exactly the report format the mock reads. The images are
built from separate contexts, which is why this is a copy and not an import.
``tests/test_loader_copy.py`` fails if the two drift apart.
"""
