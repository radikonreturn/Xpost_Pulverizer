# Use an official Python light-weight image
FROM python:3.11-slim

# Set the working directory in the container
WORKDIR /app

# Copy only the requirements first to cache the pip install step
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application
COPY . .

# Required environment variables for Textual TUI colors
ENV TERM=xterm-256color
ENV COLORTERM=truecolor

# Set the TUI as the default entry point. 
# Users can override this to run the CLI version instead.
ENTRYPOINT ["python", "xpost_pulverizer_tui.py"]
