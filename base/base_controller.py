from abc import ABC, abstractmethod

class BaseController(ABC):
    @abstractmethod
    def take_off(self)-> None:
        """ 以指定速度和高度起飞 """
        pass    

    @abstractmethod
    def land(self)-> None:
        """ 以指定速度降落 """
        pass

    @abstractmethod
    def get_status(self)-> dict:
        """ 返回 飞行器状态信息，包含电量和高度 """
        pass

    @abstractmethod
    def stop(self):
        """ 停止飞行，并断开和平台的连接 """
        pass

    @abstractmethod
    def streaming(self) -> None:
        """ 播放机载视频流 """
        pass