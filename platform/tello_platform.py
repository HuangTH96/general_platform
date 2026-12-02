from platform.base.base_platform import BasePlatform
from platform.base.utils import load_config

from djitellopy import Tello, TelloException

# 需要查看机载视频流
from typing import Optional
import time
import threading
import cv2
import numpy as np

class ConnectError(RuntimeError): ...
class TakeoffError(RuntimeError): ...

class TelloPlatform(BasePlatform):
    """ 调用Tello SDK 控制 Tello 飞行器

    为了保证指令的顺序执行，所有方法都走 _call 函数

    Attributes:
        cfg (dict): 配置文件内容
        streamon(bool):  是否展示机载相机画面
        min_battery: 允许起飞的最小电量

        _lock(threading.RLock): 指令锁，保证指令按顺序执行
        _last_cmd_t (float): 上一次发送命令的时间戳

        _stop_keepalive (threading.Event): 停止保活线程的事件
        _frame_reader(BackgroundFrameRead): 后台启动线程读取图像帧  
        _keepalive_thread (threading.Thread): 保活线程
        
        tello (Tello): Tello 对象

        _keepalive_thread: 保活线程        
    """
    def __init__(self, cfg_path: str = "config.yaml") -> None:
        self.cfg = load_config(cfg_path)
        self.streamon = self.cfg.get("streamon", False)
        self.min_battery = self.cfg.get("min_battery", 10)

        self._lock = threading.RLock()
        self._last_cmd_t = time.time()      

        self._stop_keepalive = threading.Event()    
        self._frame_reader = None          

        # 连接 Tello
        self.tello = self._init_tello()

        # 连接成功后，启动保活线程
        if self.tello is not None: 
            self._keepalive_thread = threading.Thread(target=self._keep_alive, daemon=True)
            self._keepalive_thread.start()
            
            # 启动视频流
            if self.streamon:
                self._start_stream()

    def _init_tello(self) -> Tello:
        """ 初始化 Tello 
        
        创建Tello对象，连接Tello，并检查电量是否足够起飞

        Args:
            streamon (bool): 是否开启视频流，默认为 False

        Returns:
            Tello: Tello 对象
        """

        tello = Tello()

        # 确认连接
        try:
            tello.connect()
            battery = tello.get_battery()
        except TelloException as e:
            raise ConnectError(f"连接 Tello 失败: {e}") from e

        if battery < self.min_battery:
            tello.end()
            raise ConnectError(f"电池电量 {battery}% 低于 {self.min_battery}%，请先充电。")

        return tello

    def _call(self, fn, *args, **kwargs):
        """ 所有Tello指令统一走这里：串行 + 刷新计时 """
        with self._lock:
            try: 
                return fn(*args, **kwargs)
            finally:
                self._last_cmd_t = time.time()
            
    def _keep_alive(self) -> None:
        """ 保持与 Tello 的连接 
        
        每秒检查一次，如果距离上次指令超过 5 秒，则发送保活指令
        """
        while not self._stop_keepalive.wait(1.0):    
            if time.time() - self._last_cmd_t >= 5:
                try:
                    self._call(self.tello.send_keepalive)
                except TelloException as e:
                    print(f"保活失败: {e}")
    
    def take_off(self) -> None:
        """ 触发起飞 
        
        Tello 无法指定起飞速度和高度；如有必要，可通过其他 API 实现
        """
        self._call(self.tello.takeoff)

        # 判断起飞成功
        if not self.wait_until_hovering(timeout=self.cfg.get("hovering_timeout", 5)):
            raise TakeoffError("起飞后未进入悬停\n")

    def is_hovering(self) -> bool:
        """ 是否悬停

        非常笨的方法，原地等5s后默认起飞成功，进入悬停
        """
        time.wait(5)
        return bool(self.tello.is_flying)

    def land(self) -> bool:
        """ 触发降落 
        
        Tello 不支持指定降落速度

        Returns:
            bool 是否降落成功
        """
        self._call(self.tello.land)

        return not self.tello.is_flying

    def get_status(self) -> dict:
        """ 获取飞机状态
        
        Returns:
            dict 返回姿态、电池电量、飞行高度
        """
        return {
            "attitude": {
                'pitch': self.tello.get_pitch(),
                'roll': self.tello.get_roll(),
                'yaw': self.tello.get_yaw()
            },
            "battery": self._call(self.tello.get_battery),
            "height": self.tello.get_height(),      # 读取状态包缓存，不用走 _call
        }

    def _start_stream(self) -> None:
        """ 启动视频流，并等待第一帧 """
        self._call(self.tello.streamon)

        try:
            self._frame_reader = self.tello.get_frame_read()
        except TelloException as e:
            raise ConnectError(f"视频流初始化失败: {e}") from e

    def get_frame(self) -> Optional[np.ndarray]:
        """ 获取最新一帧RGB图像
        
        Returns:
            RGB 图像；如果视频流未开启，则返回None
        """
        if self._frame_reader is None:
            return None

        frame = self._frame_reader.frame
        return None if frame is None else frame.copy()

    def stream(self) -> None:
        """ 阻塞显示
        
        按 q 退出
        """
        win_name = self.cfg.get('vis_win_name', '')
        delay = max(1, int(1000 / self.cfg.get('fps', 30)))
        try:
            while True:
                frame = self.get_frame()
                if frame is not None:
                    cv2.imshow(win_name, cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
                if cv2.waitKey(delay) & 0xFF == ord('q'):
                    break
        finally:
            cv2.destroyAllWindows()

    def stop(self) -> None:
        """ 停止飞行

        具体动作为： 直接降落 -> 关闭视频流 -> 关闭保活线程 -> 断开连接 
        """
        try:
            if self.tello.is_flying:
                self.land()
        except TelloException as e:
            print(f"降落失败： {e}")
        finally:
            self._stop_keepalive.set()

            if self._keepalive_thread is not None:
                self._keepalive_thread.join(timeout=2)

            if self._frame_reader is not None:
                self._frame_reader.stop()
                try:
                    self.tello.streamoff()
                except TelloException:
                    pass
            self.tello.end()

    def emergency_stop(self):
        """ 紧急杀停
        
        立刻停止电机转动
        """
        self.tello.emergency()    # 不走 _call

            