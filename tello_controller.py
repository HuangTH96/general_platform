from base.base_controller import BaseController
from base.utils import load_config

from djitellopy import Tello, TelloException

# 需要查看机载视频流
import time
import threading
import numpy as np
import cv2

class TelloController(BaseController):
    def __init__(self, cfg_path: str = "config.yaml") -> None:
        self.tello = self._init_tello()
        self.cfg = load_config(cfg_path)
        self.keeplive_thread = threading.Thread(target=self._keep_alive)    # 保活线程
        self.stop_keepalive_event = threading.Event()                                 # 停止保活线程的事件
        self.stream_thread = threading.Thread(target=self.start_streaming) if self.cfg.get("streamon", False) else None

    def _init_tello(self, streamon: bool = False) -> Tello:
        """ 初始化 Tello 
        
        Args:
            streamon (bool): 是否开启视频流，默认为 False

        Returns:
            Tello: Tello 对象
        """

        tello = Tello()

        # 确认连接
        try:
            tello.connect()
        except TelloException as e:
            print(f"连接 Tello 失败: {e}")
            raise e

        # 检查电量
        battery = tello.get_battery()
        if battery < 10:
            print(f"剩余电量：{battery}, 电量不足，拒绝起飞。")
            tello.end()
            raise Exception("电池电量低于20%")

        # 启动保活线程
        self.keeplive_thread.start()

        # 启动视频流线程
        if self.stream_thread is not None:
            self.stream_thread.start()
            self.stop_stream_event = threading.Event()
        else:
            self.streamon = False
            tello.streamoff()

        return tello

    def _keep_alive(self):
        """ 保持与 Tello 的连接 """
        while not self.stop_keepalive_event.wait(5.0):
            if time.time() - self._last_cmd >= 5:
                try:
                    self.tello.send_keepalive()
                except TelloException as e:
                    print(f"保活失败: {e}")

    def take_off(self) -> None:
        """ 以指定速度和高度起飞 """
        # TODO: tello.takeoff() 不支持指定高度和速度，后续可通过 SDK 指令实现
        self.tello.takeoff()

    def land(self) -> None:
        """ 以指定速度降落 """
        # TODO: tello.land() 不支持指定速度，后续可通过 SDK 指令实现
        self.tello.land()

    def get_status(self) -> dict:
        return {
            "battery": self.tello.get_battery(),
            "height": self.tello.get_height(),
        }

    def stop(self):
        """ 停止飞行

        具体动作为： 降落 -> 关闭视频流 -> 关闭保活线程 -> 断开连接
        
        """
        self.land()

        if self.streamon:
            self.tello.streamoff()
            self.stop_stream_event.set()
            self.stream_thread.join()

        self.stop_keepalive_event.set()
        self.tello.end()

    def _stream_init_success(self, frame_reader) -> bool:
        """ 阻塞，等待视频流初始化 
        
        如果无法在 5 秒内获取到视频流帧，则认为视频流初始化失败
        """
        start = time.time()
        while True:
            frame = frame_reader.frame
            if frame is not None:
                return True
            if time.time() - start > 5:
                return False
            time.sleep(0.1)
    
    def start_streaming(self) -> None:
        frame_reader = self.tello.get_frame_read()

        # 阻塞，等待视频流初始化
        if not self._stream_init_success(frame_reader):
            raise Exception("视频流初始化失败，无法播放视频流")

        self.stream_thread.start()


            