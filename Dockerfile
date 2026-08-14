FROM apify/actor-python-playwright:3.12

COPY . ./

RUN pip install --no-cache-dir -e . && \
    pip install --no-cache-dir apify

CMD ["python3", "apify_actor_main.py"]
