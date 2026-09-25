import sys, os
# Ensure the project root is in PYTHONPATH
project_root = os.path.abspath(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from api import pipeline_instance, settings
from database import get_db_session, WeatherRecordDB

# Ensure demo mode is off and scheduler is disabled
settings.DEMO_MODE = False
settings.SCHEDULER_ENABLED = False

# Run the pipeline
result = pipeline_instance.run(raise_on_concurrent=False)
print('Pipeline run status:', result.status)
print('Freshness:', getattr(result, 'freshness', None))
print('Data timestamp:', getattr(result, 'data_timestamp', None))

# Query DB for inserted thermal results
with get_db_session() as session:
    count = session.query(WeatherRecordDB).filter(WeatherRecordDB.thermal_result != None).count()
    print('Number of records with thermal_result:', count)
    sample = session.query(WeatherRecordDB).filter(WeatherRecordDB.thermal_result != None).first()
    if sample:
        print('Sample record ID:', sample.id)
        print('Thermal result sample:', sample.thermal_result)
