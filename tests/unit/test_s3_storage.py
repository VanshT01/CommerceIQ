import pytest

boto3 = pytest.importorskip("boto3")
from botocore.stub import ANY, Stubber  # noqa: E402

from cloud.s3_storage import S3Config, S3Storage  # noqa: E402
from ingestion.download_data import sha256_file  # noqa: E402


@pytest.fixture
def s3():
    client = boto3.client("s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test")
    return S3Storage(S3Config(bucket="bucket", prefix="cq"), client=client)


def test_config_disabled_without_bucket(monkeypatch):
    monkeypatch.delenv("COMMERCEIQ_S3_BUCKET", raising=False)
    assert S3Config.from_env() is None
    monkeypatch.setenv("COMMERCEIQ_S3_BUCKET", "b")
    assert S3Config.from_env().key("raw", "x.csv") == "commerceiq/raw/x.csv"


def test_upload_new_file_encrypts_and_records_checksum(s3, tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("x\n1\n")
    with Stubber(s3.client) as st:
        st.add_client_error("head_object", service_error_code="404", http_status_code=404)
        st.add_response("put_object", {}, {"Bucket": "bucket", "Key": "cq/raw/a.csv", "Body": ANY,
                                           "ServerSideEncryption": "AES256", "Metadata": {"sha256": sha256_file(f)}})
        assert s3.upload_file(f, "cq/raw/a.csv") == "uploaded"
        st.assert_no_pending_responses()


def test_upload_skips_unchanged_file(s3, tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("x\n1\n")
    with Stubber(s3.client) as st:
        st.add_response("head_object", {"Metadata": {"sha256": sha256_file(f)}}, {"Bucket": "bucket", "Key": "k"})
        assert s3.upload_file(f, "k") == "skipped_unchanged"


def test_dry_run_does_not_put(s3, tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("y")
    with Stubber(s3.client) as st:
        st.add_response("head_object", {"Metadata": {"sha256": "different"}}, {"Bucket": "bucket", "Key": "k"})
        assert s3.upload_file(f, "k", dry_run=True) == "would_upload"
