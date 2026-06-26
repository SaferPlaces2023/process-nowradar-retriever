from .nowradar_retriever import _NowRadarRetriever

import importlib.util
if importlib.util.find_spec('pygeoapi') is not None:
    from .nowradar_retriever_processor import NowRadarRetrieverProcessor
