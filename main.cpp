#include <fstream>
#include <iostream>
#include <vector>
#include <sstream>
#include <filesystem>
#include <cstdlib>
using namespace std::filesystem;
using namespace std;

int main() {
    bool exit0 = false;
    while(exit0 == false){
    cout<<current_path()<<"> ";
    vector<string> input;
    string word,line;
    getline(cin,line);
    stringstream ss(line);
    while (ss >> word){
        input.push_back(word);
        
    }
    if(input[0] == "create"){
        ofstream file(input[1]);
        file.close();
    }
    else if(input[0] == "start"){
        create_directory(input[1]);
    }else if(input[0] == "startp"){
        create_directories(input[1]);
    }
    else if(input[0] == "ls"){
        for(const auto& entry : directory_iterator(".")){
            if (is_directory(entry.path())){
                cout<<"\033[33m"<<entry.path().filename()<<"\033[33m"<<endl;
        }else{
                cout<<"\033[37m"<<entry.path().filename()<<"\033[37m"<<endl;
            }
            
        }
    }
    else if(input[0] == "rm"){
        if(input[0] == "rm" && input[1] == "-all"){
            remove_all(input[2]);
        }
        remove(input[1]);
    }else if(input[0] == "pwd"){
        cout<<current_path()<<endl;
    }
    else if(input[0] == "cd"){
        current_path(input[1]);
    }else if(input[0] == "clear"){
        system("clear");
    }
    else if(input[0] == "cat"){
        ifstream f(input[1]);
        while (getline(f, line)) cout << line << '\n';
    }
    else if(input[0]=="shutdown"){
        system("systemctl poweroff");
    }
    else if(input[0]=="exit"){
        exit0 = true;
    }
    else{
    cout<<"unknown command --> "<<input[0]<<"?"<<endl;
}

}
    return 0;
}