"""Print failing node IDs immediately; leave pytest outcomes and exits intact."""
def pytest_runtest_logreport(report):
    if report.failed:
        print(f'\n[MASTER_FAILURE] {report.nodeid} stage={report.when}', flush=True)


def pytest_collectreport(report):
    if report.failed:
        print(f'\n[MASTER_COLLECTION_FAILURE] {report.nodeid}', flush=True)
