import torch
from torch import nn


class MNISTCNN(nn.Module):
    def __init__(self):
        super().__init__()

        self.features = nn.Sequential(
            # (N, 1, 28, 28) -> (N, 32, 28, 28)
            nn.Conv2d(1, 32, kernel_size=3, padding=1),
            nn.ReLU(),
            # -> (N, 32, 14, 14)
            nn.MaxPool2d(kernel_size=2),
            # -> (N, 64, 14, 14)
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.ReLU(),
            # -> (N, 64, 7, 7)
            nn.MaxPool2d(kernel_size=2),
        )

        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Linear(64 * 7 * 7, 128),
            nn.ReLU(),
            nn.Linear(128, 10),
        )

    def forward(self, x):
        x = self.features(x)
        return self.classifier(x)


if __name__ == "__main__":
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    model = MNISTCNN().to(device)
    model.eval()

    # Tao 8 anh gia lap de kiem tra kich thuoc dau ra.
    inputs = torch.rand(8, 1, 28, 28, device=device)

    with torch.no_grad():
        outputs = model(inputs)

    assert outputs.shape == (8, 10)
    assert torch.isfinite(outputs).all().item()

    print("Thiet bi:", device)
    print("Dau vao:", tuple(inputs.shape))
    print("Dau ra:", tuple(outputs.shape))
    print("So tham so:", sum(p.numel() for p in model.parameters()))
    print("Kiem tra CNN thanh cong.")
