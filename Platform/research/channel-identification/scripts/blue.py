"""Read-only optional regression against an installed legacy Blue asset."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'backend/src'))
from ns3_factory_backend.recorded_channels import inspect

record=inspect(Path(sys.argv[1]),'uwa-blue-1-element-0',verify=True)
print('uwa-blue-1-element-0 1 verified',record['manifest_sha256'])
