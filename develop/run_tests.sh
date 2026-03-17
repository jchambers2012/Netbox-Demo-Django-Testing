export DJANGO_LOG_LEVEL=DEBUG
export ROCKET_IN_CICD_TEST_ENVIRONMENT=True
export ROCKET_ARTIFACTS_PATH=/tmp/store_artifacts
pwd
echo "------------------------------------"
echo "Removing old tests (if any)"
cd /opt/netbox/netbox/extras/tests/
rm -f test_rc_*.py || exit 0
echo "------------------------------------"
echo "copying new tests in"
cd /project/netbox_scripts/
for f in *.py ; do
    if grep -q 'from django.test import TestCase' "$f"; then
    echo "Found 'from django.test import TestCase' in $f"
    echo "Copying $f to /opt/netbox/netbox/extras/tests/test_rc_$(basename $f)"
    cp $f /opt/netbox/netbox/extras/tests/test_rc_$(basename $f)
    fi
done
echo "------------------------------------"
echo "post-copy /opt/netbox/netbox/extras/tests/"
ls -la /opt/netbox/netbox/extras/tests/
cd /opt/netbox
mkdir -p /tmp/store_artifacts
echo "------------------------------------"
echo "Running Pre Tests Tasks"
# To allow the test to run in parallel processes add the "--parallel 10" to each of the commands below
# For more info: https://docs.djangoproject.com/en/5.2/topics/testing/advanced/#defining-a-test-runner
coverage run --append --rcfile=/project/pyproject.toml --source="netbox/" netbox/manage.py test netbox/ --tag=pre_rkt_test --keepdb -v 3 --debug-mode || exit 1
echo "------------------------------------"
echo "Running ALL RKT TESTS"
coverage run --append --rcfile=/project/pyproject.toml --source="netbox/" netbox/manage.py test netbox/ --tag=rkt_test --keepdb -v 3 --debug-mode || exit 1
echo "Running Extra RKT TESTS"
coverage run --append --rcfile=/project/pyproject.toml --source="netbox/" netbox/manage.py test netbox/ --tag=rkt_test_extra --keepdb -v 3 --debug-mode || exit 1
coverage report --skip-covered --include "*test_rc_*" --rcfile=/project/pyproject.toml
coverage html --no-skip-covered --include "*test_rc_*" --directory=/tmp/store_artifacts/html/ --rcfile=/project/pyproject.toml
