"""Opt-in actual local ClamAV engine with an explicitly synthetic signature DB."""
import os

import pytest
from app.config import settings
from app.modules.security.services.malware_scanner import (
    MalwareDetectedError,
    require_clean_scan,
    scan_malware,
)

SYNTHETIC_CLAM_MARKER = b'WEFYLABS-SYNTHETIC-CLAM-VERIFICATION-MARKER-20261101'


@pytest.mark.asyncio
async def test_actual_isolated_clam_engine_clean_and_synthetic_signature_detection():
    if os.getenv('MASTER_CLAMAV_ENGINE_VERIFICATION') != '1':
        pytest.skip('Requires explicitly enabled isolated local ClamAV engine')
    assert settings.ENV == 'testing'
    assert settings.CLAMAV_HOST == 'wefylabs-master-antivirus' and settings.CLAMAV_PORT == 3310
    clean = await require_clean_scan(b'Synthetic local brochure text, no marker.')
    assert clean.status == 'CLEAN'
    marked = b'Synthetic verification only\n' + SYNTHETIC_CLAM_MARKER + b'\n'
    result = await scan_malware(marked)
    assert result.status == 'INFECTED'
    assert result.signature.startswith('WefyLabs.Synthetic.Marker')
    with pytest.raises(MalwareDetectedError):
        await require_clean_scan(marked)
