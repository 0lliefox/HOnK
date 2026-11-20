"""Cached intermediate results (pickles), so that a re-run can skip slow parsing, in the build's own cache folder.

Up to v1.6.0 the folder was read from config.yaml in the working directory, whatever the build's config said: a build
run elsewhere (the release job runs in a directory of its own) stopped at its first cache write (get_config exits on a
missing file), and builds with configs of their own shared the repository's .cache, each reading what an earlier one
had written.
"""
import logging
import os
import pickle


class PickleManager:
    def __init__(self, should_cache, pause_timer=None, resume_timer=None, cache_dir='.cache'):
        self.should_cache = should_cache
        self.cache_dir = cache_dir
        self.pause_timer = pause_timer
        self.resume_timer = resume_timer

    def save(self, filepath, data):
        if self.should_cache:
            if self.pause_timer:
                self.pause_timer()

            cache_dir = self.get_cache_dir(filepath)
            with open(cache_dir, 'wb') as f:
                pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
                logging.info(f"Saved to pickle file, '{cache_dir}'")

            if self.resume_timer:
                self.resume_timer()

    def load(self, filepath):
        if self.should_cache:
            cache_dir = self.get_cache_dir(filepath)
            if os.path.exists(cache_dir):
                logging.info(f"Loading file from cache, '{cache_dir}'")
                with open(cache_dir, 'rb') as f:
                    data = pickle.load(f)
                logging.info("Finished loading from cache")
                return data
        return None

    def get_cache_dir(self, filepath):
        file_name = os.path.splitext(filepath)[0].split('/')[-1]
        os.makedirs(self.cache_dir, exist_ok=True)
        return f"{self.cache_dir}/{file_name}.pkl"

