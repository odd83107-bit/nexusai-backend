# Use the official Playwright Python image with Chromium pre-installed
FROM mcr.microsoft.com/playwright/python:v1.49.1-noble

# Set working directory
WORKDIR /app

# Copy dependency manifest first (better Docker layer caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Playwright's browser (a ~750 MB layer) depends only on the pip version above, so it comes BEFORE the code:
# a code-only change then rebuilds just the small layers below instead of downloading Chromium again.
RUN python -m playwright install chromium

# Copy the application code
COPY . .

# Expose the port that the app runs on
# Cloud platforms inject the actual port via $PORT
ENV PORT=8000
EXPOSE 8000

# Start the FastAPI app with uvicorn
CMD ["sh", "-c", "python -m uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000}"]
