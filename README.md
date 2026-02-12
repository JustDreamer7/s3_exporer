# S3 Browser

A Streamlit-based web application for exploring and managing Amazon S3 buckets. Browse files in a tree structure, upload, download, and delete objects with an intuitive interface.

## Features

- **Tree View Navigation**: Browse S3 bucket contents in a hierarchical tree structure
- **File Operations**: Upload, download, and delete files
- **Search Functionality**: Search files by name
- **Multiple S3 Connections**: Support for multiple S3 configurations
- **Responsive UI**: Clean, modern interface built with Streamlit

## Installation

### Prerequisites

- Python 3.12 or higher
- Access to Amazon S3 buckets

### Install Dependencies

Using uv (recommended):
```bash
uv venv --python 3.12
uv sync
```

Or using pip:
```bash
pip install -r requirements.txt
```

## Configuration

Create a YAML configuration file at `~/configs/s3/s3.yml` with your S3 connection details:

```yaml
my-s3-connection:
  endpoint_url: https://s3.amazonaws.com
  aws_access_key_id: YOUR_ACCESS_KEY
  aws_secret_access_key: YOUR_SECRET_KEY
  bucket: your-bucket-name

another-connection:
  endpoint_url: https://custom-s3-endpoint.com
  aws_access_key_id: ANOTHER_ACCESS_KEY
  aws_secret_access_key: ANOTHER_SECRET_KEY
  bucket: another-bucket
```

Each top-level key represents a different S3 connection that can be selected in the app.

## Usage

Run the application:

```bash
streamlit run main.py
```

Open your browser to the provided URL (typically http://localhost:8501).

1. Select an S3 connection from the sidebar dropdown
2. Browse your bucket's file structure
3. Use the search box to find specific files
4. Click on files to view details and perform operations
5. Upload files by selecting a folder and using the upload section in the sidebar

## Project Structure

```
s3_browser/
├── main.py                 # Main Streamlit application
├── app/
│   ├── config.py          # Configuration loading utilities
│   ├── styles.py          # CSS styles for the UI
│   └── core/
│       ├── s3_hook.py     # S3 client wrapper
│       ├── schema.py      # Data models
│       └── tree_node.py   # Tree structure utilities
├── requirements.txt       # Python dependencies
├── pyproject.toml         # Project configuration
└── README.md             # This file
```

### Linting and Formatting

The project uses Ruff for code quality:

```bash
uv run ruff check .
uv run ruff format .
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

Copyright (c) 2026 Andrew Pochestnev