"""Three-stage frame filter — discards 90 %+ before any classifier runs.

B1 MOG2 motion · B2 YOLOv8n person · B3 Farneback optical-flow chaos.
Sequential stages of one cascade; each narrows what the next one sees.
Every gate is recall-biased (FR-M03-13).
"""
